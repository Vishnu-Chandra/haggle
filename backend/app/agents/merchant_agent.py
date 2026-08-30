import json
from decimal import Decimal
from sqlalchemy.orm import Session
import google.generativeai as genai

from app.core.config import settings
from app.models.product import Product
from app.models.policy import MerchantPolicy
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.services.negotiation_engine import (
    evaluate_negotiation
)



class MerchantAgent:
    def __init__(self):
        # Configure Gemini API Key
        genai.configure(api_key=settings.GEMINI_API_KEY)
        self.model = genai.GenerativeModel("gemini-2.5-flash")

    def negotiate(
        self,
        db: Session,
        negotiation_id: str,
        product_id: str,
        buyer_price: Decimal,
        quantity: int
    ) -> dict:
        """
        Evaluate a buyer's offer using a deterministic policy engine,
        then draft a conversational response using Gemini LLM.
        """
        # 1. Fetch Product and Policy details
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return {"status": "REJECT", "reason": "product_not_found"}

        policy = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == product.merchant_id).first()
        if not policy:
            return {"status": "REJECT", "reason": "merchant_policy_not_found"}

        original_price = Decimal(str(product.price))
        cost_price = Decimal(str(product.cost_price))
        max_discount = Decimal(str(policy.max_discount_percent))
        min_margin = Decimal(str(policy.min_margin_percent))
        max_order_val = Decimal(str(policy.max_order_value))

        # 2. RUN DETERMINISTIC HAGGLE ENGINE FIRST (via authoritative negotiation engine)
        result = evaluate_negotiation(
            db=db,
            product_id=product_id,
            buyer_price=buyer_price,
            quantity=quantity,
            negotiation_id=negotiation_id
        )

        if result["status"] == "ERROR":
            return {"status": "REJECT", "reason": result["message"]}

        decision = result["status"]
        counter_price = Decimal(result["counter_price"]) if result.get("counter_price") else None
        discount_percent = Decimal(result["discount_percent"]) if result.get("discount_percent") else None
        margin_percent = Decimal(result["margin_percent"]) if result.get("margin_percent") else None
        violations = result.get("violations", [])

        if decision == "ACCEPT":
            reason_context = "The buyer's offer is fully compliant with all merchant policies."
        elif decision == "COUNTER":
            reason_context = f"The buyer's offer violates minimum pricing constraints. Counter-offer is generated at calculated floor price: {counter_price}."
        else:
            reason_context = f"The buyer's offer is rejected because no valid counter-offer can be made. Reason: {result['reason']}."


        # Fetch previous negotiation history for conversation flow
        previous_offers = (
            db.query(Offer)
            .filter(Offer.negotiation_id == negotiation_id)
            .order_by(Offer.created_at.asc())
            .all()
        )
        history_summary = []
        for idx, prev in enumerate(previous_offers):
            history_summary.append({
                "turn": idx + 1,
                "buyer_price": float(prev.buyer_price),
                "counter_price": float(prev.offered_price),
                "status": prev.status,
                "reason": prev.reason
            })

        # 3. CONSTRUCT SYSTEM PROMPT FOR GEMINI
        system_prompt = f"""You are Haggle, a professional, friendly AI merchant negotiation assistant.
A buyer is proposing to purchase a product, and our deterministic Haggle policy engine has already evaluated the offer and made a financial decision.

Your ONLY job is to draft a polite, conversational message to the buyer explaining this decision. You must NOT make any pricing decisions or change any prices.

=== PRODUCT DETAILS ===
- Name: {product.name}
- Description: {product.description}
- Original Retail Price: {float(original_price)}

=== TRANSACTION CONTEXT ===
- Buyer Offered Price: {float(buyer_price)}
- Quantity Requested: {quantity}

=== HAGGLE POLICY ENGINE OUTCOME ===
- Decision: {decision}
- Proposed Price: {float(counter_price) if counter_price else 'N/A'} (Only applicable if decision is COUNTER)
- Reason Context: {reason_context}

=== RULES ===
1. You must state the exact decision ({decision}) and, if countering, the exact counter-offer price determined by the policy engine ({float(counter_price) if counter_price else 'N/A'}). Do NOT invent, negotiate, or propose any other price.
2. Be polite and helpful.
3. Keep your response conversational, concise, and focused on the explanation.
"""

        prompt_content = f"{system_prompt}\n\n"
        if history_summary:
            prompt_content += f"Previous negotiation history in this session:\n{json.dumps(history_summary, indent=2)}\n\n"
        prompt_content += f"Buyer offer: {float(buyer_price)} per unit for a quantity of {quantity}. Write the response message:"

        # 4. QUERY GEMINI FOR DIALOGUE WRITING
        conversational_reason = ""
        try:
            response = self.model.generate_content(prompt_content)
            conversational_reason = response.text.strip()
        except Exception as e:
            # Fallback to predefined template if API fails
            if decision == "ACCEPT":
                conversational_reason = f"We are happy to accept your offer of {float(buyer_price)} per unit. Let's proceed with the purchase."
            elif decision == "COUNTER":
                conversational_reason = f"We can't do {float(buyer_price)}, but we can offer a counter-price of {float(counter_price)} per unit."
            else:
                conversational_reason = f"Thank you for your offer, but we are unable to accept it at this time due to policy violations: {reason_context}."

        return {
            "status": decision,
            "product_id": product_id,
            "original_price": original_price,
            "buyer_price": buyer_price,
            "counter_price": counter_price,
            "discount_percent": discount_percent,
            "margin_percent": margin_percent,
            "reason": conversational_reason,
            "checks": result["checks"],

            "violations": violations
        }
