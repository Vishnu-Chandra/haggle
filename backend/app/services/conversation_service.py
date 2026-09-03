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

    message = llm_service.generate_content(
        prompt=prompt,
        max_output_tokens=150
    )
    return _enforce_deterministic_prices(message, policy_output)


def _enforce_deterministic_prices(message: str, policy_output: dict) -> str:
    """Reject an LLM narration that introduces a non-engine INR price."""
    allowed = {
        str(value).replace(",", "")
        for key, value in policy_output.items()
        if key in {
            "buyer_price", "counter_price", "bundle_price", "original_total",
            "savings", "discount_percent", "margin_percent"
        }
        and value is not None
    }
    narrated_prices = {
        value.replace(",", "")
        for value in re.findall(r"₹\s*([0-9][0-9,]*(?:\.\d{1,2})?)", message)
    }
    if narrated_prices.issubset(allowed):
        return message

    quantity = policy_output.get("quantity")
    counter_price = policy_output.get("counter_price")
    bundle_price = policy_output.get("bundle_price")
    buyer_price = policy_output.get("buyer_price")
    if counter_price is not None:
        return f"I can offer ₹{counter_price} for {quantity or 1} unit(s)."
    if bundle_price is not None:
        return f"The bundle price is ₹{bundle_price}."
    if policy_output.get("decision") == "ACCEPT" and buyer_price is not None:
        return f"Your offer of ₹{buyer_price} is accepted."
    return message


INTENT_PROMPT = """
You are the intent-understanding component of Haggle,
an AI-native commerce negotiation system.

Understand the buyer's current message using the
previous conversation as context.

Possible intents:

PRICE_OFFER
BUNDLE_REQUEST
QUANTITY_REQUEST
PRICE_INQUIRY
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
  "quantity": null
}

Examples:

1. Price offer:
   Buyer: "I'll pay 4200 for this" or "4200 rupees" or "My price offer is 4200" or "How about 4500?"
   Output:
   {
     "intent": "PRICE_OFFER",
     "buyer_price": 4200,
     "product_name": null,
     "quantity": null
   }

2. Decimal Price offer:
   Buyer: "My price offer is 4634.15 for this product."
   Output:
   {
     "intent": "PRICE_OFFER",
     "buyer_price": 4634.15,
     "product_name": null,
     "quantity": null
   }

3. Bundle request without product:
   Buyer: "Can I get a bundle discount?"
   Output:
   {
     "intent": "BUNDLE_REQUEST",
     "buyer_price": null,
     "product_name": null,
     "quantity": null
   }

4. Bundle request with product:
   Buyer: "Add the mouse." or "Add the JBL Tune to the bundle."
   Output:
   {
     "intent": "BUNDLE_REQUEST",
     "buyer_price": null,
     "product_name": "mouse",
     "quantity": null
   }

5. Accepting counter offer:
   Buyer: "I accept" or "Deal" or "I agree to that price"
   Output:
   {
     "intent": "ACCEPT_COUNTER",
     "buyer_price": null,
     "product_name": null,
     "quantity": null
   }

6. Rejecting counter offer:
   Buyer: "No thanks" or "Too high, cancel"
   Output:
   {
     "intent": "REJECT_COUNTER",
     "buyer_price": null,
     "product_name": null,
     "quantity": null
   }

7. Quantity price offer (the price is the total for all requested units):
   Buyer: "I'll buy 3 shirts for ₹2500."
   Output:
   {
     "intent": "PRICE_OFFER",
     "buyer_price": 2500,
     "product_name": "shirt",
     "quantity": 3
   }

8. Quantity request without a price:
   Buyer: "I need two shirts." or "Can you give me a discount if I buy 3?" or "What if I buy 2?"
   Output:
   {
     "intent": "QUANTITY_REQUEST",
     "buyer_price": null,
     "product_name": "shirt",
     "quantity": 2
   }

9. Follow-up confirmation to check price ("do that", "yes", "okay", "go ahead"):
   Previous conversation discusses checking pricing for quantity or bundle.
   Buyer: "do that" or "yes" or "okay" or "go ahead" or "check it"
   Output:
   {
     "intent": "PRICE_INQUIRY",
     "buyer_price": null,
     "product_name": null,
     "quantity": null
   }

10. Asking for price / quote on current context ("what is the price for it?", "how much?"):
   Buyer: "What is the price for it?" or "How much?" or "What can you offer?" or "What's your best price?" or "How much for those?"
   Output:
   {
     "intent": "PRICE_INQUIRY",
     "buyer_price": null,
     "product_name": null,
     "quantity": null
   }

Rules:

1. If the buyer proposes, mentions, or offers a target price to pay (e.g., "4200", "₹4200", "4200 rupees", "offer is 4200", "4634.15"), intent MUST be "PRICE_OFFER" and buyer_price MUST be the numerical value (float/int).
2. Extract product_name when the buyer mentions a specific product to bundle or inquire about. If no product is mentioned, product_name must be null.
3. Extract a quantity only when the buyer explicitly states one in the current message. Understand numeric and word forms such as "3", "three", "two units", "2". If absent, quantity must be null; never default it to 1.
4. If no price is proposed by the buyer, buyer_price must be null. A price paired with a quantity (for example, "3 for ₹2500") is the total offer, never a per-unit amount.
5. If the buyer asks for a quote or asks to proceed with pricing (e.g. "do that", "what is the price for it?", "how much?", "what can you offer?", "what's your best price?"), intent is "PRICE_INQUIRY" and buyer_price is null.
6. Use previous conversation to understand short messages like "do that", "yes", "add the mouse".
7. Never calculate discounts.
8. Never calculate margins.
9. Never invent prices.
10. Never decide ACCEPT, COUNTER, or REJECT.
11. Never override merchant policies.
12. All monetary values are INR.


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
        temperature=0.0,
        max_output_tokens=200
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
        "quantity": data.get("quantity")
    }
