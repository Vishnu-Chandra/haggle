import json
import re
from app.services import llm_service

SYSTEM_PROMPT = """
You are Haggle, an AI merchant conversation agent.

Your job is ONLY to communicate decisions made by the
deterministic Haggle policy engine.

You MUST NOT:
- calculate prices
- calculate discounts
- calculate margins
- invent counter offers
- change a counter price
- override a rejection
- reveal merchant cost price
- claim payment succeeded without confirmation

The policy engine is the source of truth.

You receive structured policy output containing:
- decision
- buyer price
- counter price
- bundle price
- policy violations
- allowed discount
- required margin
- savings

Your job is to turn that information into a concise,
professional conversational response.

For accepted bundle offers (decision: ACCEPT with a bundle price), clearly state
the bundle price and products offered to the buyer.

Never introduce a price that is not present in the
policy output.

All monetary values in this application are in INR.

Always display monetary values using the ₹ symbol.
Never use $, USD, dollars, euros, or any other currency.
"""


def generate_negotiation_message(
    buyer_message: str,
    policy_output: dict
) -> str:
    """
    Generate a conversational merchant response using Gemini.

    The policy_output dict must contain the deterministic decision
    from the Haggle engine (decision, buyer_price, counter_price,
    violations etc.). Gemini's role is only to narrate this outcome
    in natural language — it must not invent or change any prices.
    """

    prompt = f"""{SYSTEM_PROMPT}

Buyer message:

{buyer_message}

Haggle policy engine output:

{policy_output}

Generate a concise merchant response.

The financial decision and all prices MUST remain
exactly as provided by the policy engine.
"""

    return llm_service.generate_content(
        prompt=prompt
    )


INTENT_PROMPT = """
You are the intent-understanding component of Haggle,
an AI-native commerce negotiation system.

Understand the buyer's current message using the
previous conversation as context.

Possible intents:

PRICE_OFFER
BUNDLE_REQUEST
QUANTITY_REQUEST
PRODUCT_QUESTION
ACCEPT_COUNTER
REJECT_COUNTER
GENERAL_NEGOTIATION
OTHER

Return ONLY valid JSON.

Required JSON format:

{
  "intent": "PRICE_OFFER",
  "buyer_price": 4200,
  "product_name": null,
  "quantity": 1
}

Examples:

1. Price offer:
   Buyer: "I'll pay 4200 for this" or "4200 rupees" or "My price offer is 4200" or "How about 4500?"
   Output:
   {
     "intent": "PRICE_OFFER",
     "buyer_price": 4200,
     "product_name": null,
     "quantity": 1
   }

2. Decimal Price offer:
   Buyer: "My price offer is 4634.15 for this product."
   Output:
   {
     "intent": "PRICE_OFFER",
     "buyer_price": 4634.15,
     "product_name": null,
     "quantity": 1
   }

3. Bundle request without product:
   Buyer: "Can I get a bundle discount?"
   Output:
   {
     "intent": "BUNDLE_REQUEST",
     "buyer_price": null,
     "product_name": null,
     "quantity": 1
   }

4. Bundle request with product:
   Buyer: "Add the mouse." or "Add the JBL Tune to the bundle."
   Output:
   {
     "intent": "BUNDLE_REQUEST",
     "buyer_price": null,
     "product_name": "mouse",
     "quantity": 1
   }

5. Accepting counter offer:
   Buyer: "I accept" or "Deal" or "I agree to that price"
   Output:
   {
     "intent": "ACCEPT_COUNTER",
     "buyer_price": null,
     "product_name": null,
     "quantity": 1
   }

6. Rejecting counter offer:
   Buyer: "No thanks" or "Too high, cancel"
   Output:
   {
     "intent": "REJECT_COUNTER",
     "buyer_price": null,
     "product_name": null,
     "quantity": 1
   }

Rules:

1. If the buyer proposes, mentions, or offers a target price to pay (e.g., "4200", "₹4200", "4200 rupees", "offer is 4200", "4634.15"), intent MUST be "PRICE_OFFER" and buyer_price MUST be the numerical value (float/int).
2. Extract product_name when the buyer mentions a specific product to bundle or inquire about. If no product is mentioned, product_name must be null.
3. If the buyer mentions a quantity (e.g. "two mice", "3 units"), extract it as quantity (integer). Default to 1 if not mentioned.
4. If no price is proposed by the buyer, buyer_price must be null.
5. Use previous conversation to understand short messages.
6. Never calculate discounts.
7. Never calculate margins.
8. Never invent prices.
9. Never decide ACCEPT, COUNTER, or REJECT.
10. Never override merchant policies.
11. All monetary values are INR.

Return ONLY JSON.
"""


def extract_buyer_intent(
    buyer_message: str,
    conversation_history: list
) -> dict:

    history_text = ""

    for item in conversation_history:
        history_text += (
            f"{item['actor']}: "
            f"{item['message']}\n"
        )

    prompt = f"""
{INTENT_PROMPT}

Previous conversation:

{history_text}
Current buyer message:

{buyer_message}
"""

    text = llm_service.generate_content(
        prompt=prompt,
        response_mime_type="application/json",
        temperature=0.0
    )

    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        data = json.loads(cleaned)
    except Exception:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
            except Exception:
                data = {}
        else:
            data = {}

    return {
        "intent": data.get("intent", "OTHER"),
        "buyer_price": data.get("buyer_price"),
        "product_name": data.get("product_name"),
        "quantity": data.get("quantity") or 1
    }
