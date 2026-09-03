"""
Phase 13: Customer Insight & Explanation Service (Groq / Gemini)
================================================================

Provides human-interpretable natural language commentary for customer recommendations.
Strictly advisory — LLM NEVER determines or modifies prices, scores, discounts,
inventory, or product IDs.
"""

from typing import Dict, Any, Optional
from app.core.config import settings

DETERMINISTIC_REASON_EXPLANATIONS = {
    "FREQUENTLY_BOUGHT_TOGETHER": "Frequently purchased together with products in your order history.",
    "BASED_ON_PURCHASE_HISTORY": "Recommended based on your recent purchases and shopping preferences.",
    "POPULAR_PRODUCT": "Trending and highly popular among Haggle shoppers right now.",
    "SIMILAR_CATEGORY": "Similar to products you've previously explored and purchased.",
    "ACTIVE_BUNDLE": "Exclusive bundle deal offering substantial combined savings.",
    "NEGOTIABLE_PRODUCT": "This product is eligible for real-time price negotiation.",
    "BETTER_BUNDLE_VALUE": "Unlock greater value by purchasing as part of this active bundle.",
}


def generate_customer_explanation(
    recommendation_type: str,
    reason_code: str,
    metadata: Optional[Dict[str, Any]] = None
) -> str:
    """
    Produces a natural language explanation for a customer recommendation.
    Uses Groq/Gemini when configured, with a 100% deterministic fallback.
    """
    metadata = metadata or {}
    fallback = DETERMINISTIC_REASON_EXPLANATIONS.get(
        reason_code,
        "Recommended based on verified store demand and catalog popularity."
    )

    # If neither Groq nor Gemini is configured, use deterministic fallback
    if not settings.GROQ_API_KEY and not settings.GEMINI_API_KEY:
        return fallback

    try:
        from app.services import llm_service
        product_name = metadata.get("product_name", "this product")
        prompt = (
            f"You are a friendly e-commerce recommendation assistant for Haggle. "
            f"Write a single, concise (1 sentence, max 15 words) customer-facing reason explaining why {product_name} "
            f"is recommended. Reason code is {reason_code}. "
            f"Do not invent fake discounts or fabricate prices. Return ONLY the sentence."
        )

        text = llm_service.generate_content(
            prompt=prompt,
            temperature=0.3
        )
        if text and len(text) > 5:
            return text.strip().replace('"', '')
        return fallback
    except Exception:
        return fallback
