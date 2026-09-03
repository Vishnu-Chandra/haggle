"""
Phase 13: Customer Insight & Explanation Service (Groq / Gemini)
================================================================

Provides human-interpretable natural language commentary for customer recommendations.
Strictly advisory — LLM NEVER determines or modifies prices, scores, discounts,
inventory, or product IDs.
"""

from typing import Dict, Any, Optional
from app.core.config import settings
from app.core.llm_cache import llm_cache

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

    Token Optimization:
    - Skips LLM calls if there is no meaningful personalized context to explain
      (e.g., empty metadata, zero savings, generic popular items).
    - Caches explanations per customer identity and canonical input payload
      to guarantee strict customer isolation and prevent redundant AI calls.
    """
    metadata = metadata or {}
    fallback = DETERMINISTIC_REASON_EXPLANATIONS.get(
        reason_code,
        "Recommended based on verified store demand and catalog popularity."
    )

    # 1. Early-exit guard: If no personalized context or no API key, return deterministic fallback
    if not metadata:
        return fallback

    # Check for meaningful personalized signals
    has_savings = float(metadata.get("savings", 0) or 0) > 0
    has_bundle_discount = float(metadata.get("bundle_discount", 0) or 0) > 0
    has_product_context = bool(metadata.get("product_name"))

    if not (has_savings or has_bundle_discount or has_product_context):
        return fallback

    if not settings.GROQ_API_KEY and not settings.GEMINI_API_KEY:
        return fallback

    # 2. Strict Customer Isolation Caching
    customer_id = str(metadata.get("customer_id") or metadata.get("user_id") or "anonymous")
    cache_payload = {
        "recommendation_type": recommendation_type,
        "reason_code": reason_code,
        **{k: v for k, v in metadata.items() if k not in ["customer_id", "user_id"]}
    }

    cache_key = llm_cache.generate_cache_key(
        service_name="customer_explanation",
        entity_id=customer_id,
        payload=cache_payload,
        version="v1"
    )

    cached_text = llm_cache.get(cache_key)
    if cached_text:
        return cached_text

    # 3. Call LLM with conservative output token limit (max 100 tokens)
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
            temperature=0.3,
            max_output_tokens=100
        )
        if text and len(text) > 5:
            clean_text = text.strip().replace('"', '')
            llm_cache.set(cache_key, clean_text, ttl_seconds=1800)
            return clean_text
        return fallback
    except Exception:
        return fallback

