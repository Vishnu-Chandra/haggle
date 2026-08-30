from google import genai
from google.genai import types

from app.core.config import settings


_client = genai.Client(api_key=settings.GEMINI_API_KEY)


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
- policy violations
- allowed discount
- required margin

Your job is to turn that information into a concise,
professional conversational response.

Never introduce a price that is not present in the
policy output.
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

    response = _client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return response.text.strip()
