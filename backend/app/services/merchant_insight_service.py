"""
AI Merchant Growth Insights Service
===================================

Generates natural language business explanations and growth recommendations
using Gemini, strictly grounded in authoritative deterministic analytics.

Gemini provides contextual narrative only.
All numbers, prices, discounts, and inventory counts are governed by backend authority.
If Gemini is unavailable, an authoritative deterministic fallback is returned.
"""

import json
from typing import List, Dict, Any
from sqlalchemy.orm import Session

from app.services.merchant_analytics import get_merchant_overview, get_negotiation_analytics
from app.services.inventory_analytics import get_merchant_inventory_analytics
from app.services.bundle_opportunity_engine import get_bundle_opportunities
from app.services import llm_service


SYSTEM_PROMPT = """
You are Haggle Intelligence, an AI business strategist for e-commerce merchants.

Your job is to analyze authoritative merchant performance data and produce concise,
actionable business insights for the merchant dashboard.

RULES:
1. Ground your insights strictly in the provided JSON metrics.
2. Do NOT invent prices, sales numbers, or inventory quantities.
3. Do NOT modify discount policies or calculate new prices.
4. Focus on:
   - Bundle opportunities (co-purchased products)
   - High negotiation demand products
   - Restock urgency for high-velocity or low-stock items
   - Growth trends and revenue realization
5. Suggest only valid action types:
   - "CREATE_BUNDLE" (for bundle opportunities)
   - "VIEW_PRODUCT" (for specific product items)
   - "VIEW_INVENTORY" (for restock or inventory items)
   - "VIEW_ANALYTICS" (for general growth trends)
6. Output ONLY valid JSON matching this schema:
{
  "insights": [
    {
      "type": "BUNDLE_OPPORTUNITY" | "INVENTORY_ALERT" | "GROWTH_TREND" | "PRICING_INSIGHT",
      "priority": "HIGH" | "MEDIUM" | "LOW",
      "title": "Short punchy title",
      "description": "Clear 1-2 sentence actionable explanation with specific product names.",
      "product_ids": ["id1", "id2"],
      "action": "CREATE_BUNDLE" | "VIEW_PRODUCT" | "VIEW_INVENTORY" | "VIEW_ANALYTICS"
    }
  ]
}
"""


def _generate_deterministic_fallback_insights(
    overview: Dict[str, Any],
    negotiations: Dict[str, Any],
    inventory: Dict[str, Any],
    bundle_opps: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """
    Produces deterministic fallback insights when LLM is unavailable.
    """
    insights = []

    # 1. Bundle Opportunities Insight
    opps = bundle_opps.get("opportunities", [])
    if opps:
        top_opp = opps[0]
        p_a = top_opp["product_a"]["name"]
        p_b = top_opp["product_b"]["name"]
        insights.append({
            "type": "BUNDLE_OPPORTUNITY",
            "priority": "HIGH" if top_opp["status"] == "STRONG_BUNDLE_OPPORTUNITY" else "MEDIUM",
            "title": f"Bundle Opportunity: {p_a} + {p_b}",
            "description": f"{p_a} and {p_b} were purchased together {top_opp['times_bought_together']} times. A bundle offer at ₹{float(top_opp['suggested_bundle_price']):,.2f} can increase average order value.",
            "product_ids": [top_opp["product_a"]["id"], top_opp["product_b"]["id"]],
            "action": "CREATE_BUNDLE",
        })

    # 2. Inventory Alert Insight
    inv_products = inventory.get("products", [])
    high_priority_stock = [p for p in inv_products if p.get("restock_priority") == "HIGH"]
    if high_priority_stock:
        p = high_priority_stock[0]
        days = p["stock_cover"]["days"]
        days_str = f"~{float(days):.0f} days" if days is not None else "0 days"
        insights.append({
            "type": "INVENTORY_ALERT",
            "priority": "HIGH",
            "title": f"Restock Urgency: {p['product_name']}",
            "description": f"{p['product_name']} has {p['stock']['available']} units remaining ({days_str} of stock). Restock soon to prevent stockout.",
            "product_ids": [p["product_id"]],
            "action": "VIEW_INVENTORY",
        })

    # 3. Negotiation Performance Insight
    haggle_share = negotiations.get("revenue", {}).get("haggle_revenue_share", "0.00")
    if float(haggle_share) > 0:
        neg_rev = float(negotiations.get("revenue", {}).get("negotiated_revenue", 0))
        insights.append({
            "type": "GROWTH_TREND",
            "priority": "MEDIUM",
            "title": "Haggle Revenue Impact",
            "description": f"AI negotiations contributed ₹{neg_rev:,.2f} ({haggle_share}% of total store revenue), successfully converting bargaining shoppers.",
            "product_ids": [],
            "action": "VIEW_ANALYTICS",
        })

    # 4. Overstock Insight
    overstocked = [p for p in inv_products if p.get("stock", {}).get("status") == "OVERSTOCKED"]
    if overstocked:
        p = overstocked[0]
        insights.append({
            "type": "PRICING_INSIGHT",
            "priority": "LOW",
            "title": f"Overstock Opportunity: {p['product_name']}",
            "description": f"{p['product_name']} currently has {p['stock']['available']} units on hand. Consider promoting it in bundle deals to accelerate sell-through.",
            "product_ids": [p["product_id"]],
            "action": "VIEW_PRODUCT",
        })

    if not insights:
        insights.append({
            "type": "GROWTH_TREND",
            "priority": "LOW",
            "title": "Store Performance Baseline Established",
            "description": "Analytics engine is actively monitoring orders, inventory velocity, and buyer negotiations to identify upcoming growth opportunities.",
            "product_ids": [],
            "action": "VIEW_ANALYTICS",
        })

    return insights


from app.core.llm_cache import llm_cache


def get_merchant_insights(db: Session, merchant_id: str) -> dict:
    """
    Returns AI-generated merchant insights with caching and deterministic fallback.
    Token optimization:
    1. Zero-data merchants skip LLM entirely and return deterministic fallback.
    2. Repeated calls with identical metrics hit the local TTL cache.
    3. LLM is strictly used for natural language explanation only.
    """
    # Fetch authoritative metrics
    overview = get_merchant_overview(db, merchant_id)
    negotiations = get_negotiation_analytics(db, merchant_id)
    inventory = get_merchant_inventory_analytics(db, merchant_id)
    bundle_opps = get_bundle_opportunities(db, merchant_id)

    completed_orders = overview.get("completed_orders", 0)
    total_rev = float(overview.get("total_revenue", 0))
    opps = bundle_opps.get("opportunities", [])
    neg_total = negotiations.get("funnel", {}).get("total", 0)
    high_priority_stock = [
        p for p in inventory.get("products", [])
        if p.get("restock_priority") in ["HIGH", "MEDIUM"]
    ]
    overstocked = [
        p for p in inventory.get("products", [])
        if p.get("stock", {}).get("status") == "OVERSTOCKED"
    ]

    total_products = len(inventory.get("products", []))

    # Token optimization guard: If merchant has no products, orders, or opportunities, return deterministic baseline
    has_meaningful_data = (
        total_products > 0
        or completed_orders > 0
        or total_rev > 0
        or len(opps) > 0
        or neg_total > 0
    )

    if not has_meaningful_data:
        fallback_insights = _generate_deterministic_fallback_insights(
            overview, negotiations, inventory, bundle_opps
        )
        return {
            "merchant_id": merchant_id,
            "source": "DETERMINISTIC_FALLBACK",
            "insights": fallback_insights,
        }

    payload = {
        "overview": {
            "total_revenue": str(overview.get("total_revenue", 0)),
            "total_profit": str(overview.get("total_profit", 0)),
            "completed_orders": overview.get("completed_orders", 0),
            "average_order_value": str(overview.get("average_order_value", 0)),
        },
        "negotiations": {
            "total": negotiations.get("funnel", {}).get("total", 0),
            "acceptance_rate": str(negotiations.get("funnel", {}).get("acceptance_rate", "0")),
            "negotiated_revenue": str(negotiations.get("revenue", {}).get("negotiated_revenue", "0")),
            "haggle_revenue_share": str(negotiations.get("revenue", {}).get("haggle_revenue_share", "0")),
        },
        "inventory": {
            "low_stock_count": inventory.get("summary", {}).get("low_stock_products", 0),
            "out_of_stock_count": inventory.get("summary", {}).get("out_of_stock_products", 0),
            "high_priority_items": [
                {
                    "name": p["product_name"],
                    "available": p["stock"]["available"],
                    "days_of_stock": str(p["stock_cover"]["days"]),
                    "priority": p["restock_priority"],
                }
                for p in inventory.get("products", [])
                if p["restock_priority"] in ["HIGH", "MEDIUM"]
            ][:3],
        },
        "bundle_opportunities": [
            {
                "product_a": o["product_a"]["name"],
                "product_b": o["product_b"]["name"],
                "times_together": o["times_bought_together"],
                "suggested_bundle_price": str(o["suggested_bundle_price"]),
                "discount_percent": str(o["discount_percent"]),
                "status": o["status"],
            }
            for o in bundle_opps.get("opportunities", [])[:3]
        ],
    }

    # Check cache first using canonical payload hash
    cache_key = llm_cache.generate_cache_key(
        service_name="merchant_insights",
        entity_id=merchant_id,
        payload=payload,
        version="v1"
    )

    cached_insights = llm_cache.get(cache_key)
    if cached_insights is not None:
        return {
            "merchant_id": merchant_id,
            "source": "AI_POWERED",
            "insights": cached_insights,
        }

    prompt = f"Analyze these authoritative metrics for merchant {merchant_id} and generate structured strategic insights:\n{json.dumps(payload, indent=2)}"

    try:
        raw_response = llm_service.generate_content(
            prompt=prompt,
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            temperature=0.2,
            max_output_tokens=300
        )

        parsed = json.loads(raw_response)
        raw_insights = parsed.get("insights", [])

        valid_insights = []
        valid_types = {"BUNDLE_OPPORTUNITY", "INVENTORY_ALERT", "GROWTH_TREND", "PRICING_INSIGHT"}
        valid_priorities = {"HIGH", "MEDIUM", "LOW"}
        valid_actions = {"CREATE_BUNDLE", "VIEW_PRODUCT", "VIEW_INVENTORY", "VIEW_ANALYTICS"}

        for item in raw_insights:
            if isinstance(item, dict) and "title" in item and "description" in item:
                raw_action = item.get("action")
                clean_action = raw_action if raw_action in valid_actions else None
                valid_insights.append({
                    "type": item.get("type") if item.get("type") in valid_types else "GROWTH_TREND",
                    "priority": item.get("priority") if item.get("priority") in valid_priorities else "MEDIUM",
                    "title": str(item["title"]),
                    "description": str(item["description"]),
                    "product_ids": [str(pid) for pid in item.get("product_ids", []) if isinstance(pid, (str, int))],
                    "action": clean_action,
                })

        if valid_insights:
            llm_cache.set(cache_key, valid_insights, ttl_seconds=1800)
            return {
                "merchant_id": merchant_id,
                "source": "AI_POWERED",
                "insights": valid_insights,
            }
    except Exception as e:
        print(f"Merchant insights AI generation failed, falling back to deterministic engine: {e}")

    fallback_insights = _generate_deterministic_fallback_insights(
        overview, negotiations, inventory, bundle_opps
    )

    return {
        "merchant_id": merchant_id,
        "source": "DETERMINISTIC_FALLBACK",
        "insights": fallback_insights,
    }


def generate_action_explanation(action: dict) -> dict:
    """
    Generates strategic AI commentary for a specific Growth Action with deterministic fallback.
    Anti-hallucination guard: Gemini is ONLY used for explanatory narrative.
    """
    action_type = action.get("type", "GROWTH_RECOMMENDATION")
    title = action.get("title", "")
    metrics = action.get("metrics", {})
    recommendation = action.get("recommendation", {})

    prompt = f"""
Provide concise merchant-facing strategic business explanation for this action:
Action Type: {action_type}
Title: {title}
Authoritative Metrics: {json.dumps(metrics)}
Authoritative Recommendation: {json.dumps(recommendation)}

Output ONLY valid JSON with exactly these 4 string keys:
{{
  "what_happened": "1 clear sentence on recent customer/inventory activity",
  "why_it_matters": "1 sentence on why this impacts merchant growth or margin",
  "recommended_action": "1 sentence on the specific recommended decision",
  "business_impact": "1 sentence on expected revenue, profit, or inventory benefit"
}}
"""

    system_instruction = (
        "You are Haggle Intelligence, an AI business strategist. "
        "Explain the deterministic merchant analytics clearly and concisely. "
        "Do not alter or hallucinate prices or discount numbers."
    )

    try:
        raw = llm_service.generate_content(
            prompt=prompt,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=0.2
        )
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and all(k in parsed for k in ["what_happened", "why_it_matters", "recommended_action", "business_impact"]):
            return {
                "what_happened": str(parsed["what_happened"]),
                "why_it_matters": str(parsed["why_it_matters"]),
                "recommended_action": str(parsed["recommended_action"]),
                "business_impact": str(parsed["business_impact"]),
                "source": "AI_POWERED"
            }
    except Exception as e:
        print(f"Action AI explanation fallback triggered: {e}")

    # Fallback explanation
    return {
        "what_happened": action.get("summary") or f"Analytics engine identified an opportunity for {title}.",
        "why_it_matters": action.get("reason") or "Taking timely merchant action optimizes inventory turns and transaction profitability.",
        "recommended_action": f"Review the recommended changes and approve when ready.",
        "business_impact": "Improves store performance and maximizes captured margin.",
        "source": "DETERMINISTIC_FALLBACK"
    }

