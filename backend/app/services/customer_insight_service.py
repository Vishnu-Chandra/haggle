"""
Phase 13: Customer Insight & Gemini Explanation Service
=======================================================

Provides human-interpretable natural language commentary for customer recommendations.
Strictly advisory — Gemini NEVER determines or modifies prices, scores, discounts,
inventory, or product IDs.
"""

import os
import json
from typing import Dict, Any, Optional

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False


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
    Uses Gemini when configured, with a 100% deterministic fallback.
    """
    metadata = metadata or {}
    fallback = DETERMINISTIC_REASON_EXPLANATIONS.get(
        reason_code,
        "Recommended based on verified store demand and catalog popularity."
    )

    api_key = os.getenv("GEMINI_API_KEY")
    if not GEMINI_AVAILABLE or not api_key:
        return fallback

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")

        product_name = metadata.get("product_name", "this product")
        prompt = (
            f"You are a friendly e-commerce recommendation assistant for Haggle. "
            f"Write a single, concise (1 sentence, max 15 words) customer-facing reason explaining why {product_name} "
            f"is recommended. Reason code is {reason_code}. "
            f"Do not invent fake discounts or fabricate prices. Return ONLY the sentence."
        )

        response = model.generate_content(
            prompt,
            generation_config={"temperature": 0.3, "max_output_tokens": 50}
        )

        text = response.text.strip().replace('"', '')
        if text and len(text) > 5:
            return text
        return fallback
    except Exception:
        return fallback
