from app.schemas.buyer import BuyerDecision
from app.services import llm_service


BUYER_SYSTEM_PROMPT = """
You are a Buyer Agent participating in autonomous commerce.

Represent the buyer's preferences and budget.

When evaluating a merchant offer, return exactly one
decision:

ACCEPT
COUNTER
REJECT

Rules:

- ACCEPT if the offer satisfies the buyer's requirements.
- REJECT if the offer exceeds the buyer's maximum budget
  or is otherwise unacceptable.
- COUNTER only when another negotiation attempt makes sense.

Never invent prices.

Never change a merchant's counter price.

Never claim payment succeeded.

Return a structured decision.
"""


def evaluate_merchant_offer(
    buyer_budget: float,
    merchant_price: float,
    product_name: str
) -> BuyerDecision:

    prompt = f"""
Product:
{product_name}

Buyer maximum budget:
₹{buyer_budget}

Merchant current offer:
₹{merchant_price}

Should the buyer ACCEPT, COUNTER, or REJECT?
"""

    response_text = llm_service.generate_content(
        prompt=prompt,
        system_instruction=BUYER_SYSTEM_PROMPT,
        response_mime_type="application/json",
        response_schema=BuyerDecision
    )

    return BuyerDecision.model_validate_json(
        response_text
    )