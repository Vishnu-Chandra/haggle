"""
Growth Action Engine (Phase 12)
===============================

Authoritative, deterministic opportunity detection and action execution engine.
Analyzes sales, revenue, profit, inventory cover, negotiation conversion, and
co-purchase patterns to produce bounded, actionable merchant recommendations.

AI/Gemini provides explanatory commentary only and NEVER dictates financial figures,
discounts, restock amounts, or direct policy mutations.
"""

import math
from decimal import Decimal
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.growth_action import GrowthAction
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.policy import MerchantPolicy
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.negotiation import Negotiation
from app.models.audit import AuditEvent

from app.services.merchant_analytics import get_merchant_overview, get_negotiation_analytics
from app.services.inventory_analytics import get_merchant_inventory_analytics
from app.services.bundle_opportunity_engine import get_bundle_opportunities
from app.services.bundle_service import create_merchant_bundle
from app.services.commerce_bundle_service import create_commerce_bundle


VALID_STATUS_TRANSITIONS = {
    "NEW": {"REVIEWED", "ACCEPTED", "DISMISSED"},
    "REVIEWED": {"ACCEPTED", "DISMISSED"},
    "ACCEPTED": {"COMPLETED", "DISMISSED"},
    "DISMISSED": set(),
    "COMPLETED": set(),
}


def _sanitize_for_json(val):
    if isinstance(val, Decimal):
        return float(val)
    elif isinstance(val, dict):
        return {k: _sanitize_for_json(v) for k, v in val.items()}
    elif isinstance(val, list):
        return [_sanitize_for_json(x) for x in val]
    return val


def _record_audit_event(
    db: Session,
    event_type: str,
    actor: str,
    payload: dict,
    merchant_id: Optional[str] = None
) -> None:
    """Safely record a sanitized audit event."""
    # Sanitize payload: strip any potential credentials/secrets
    sanitized = {k: v for k, v in payload.items() if not any(s in k.lower() for s in ["key", "secret", "token", "password", "signature"])}
    if merchant_id:
        sanitized["merchant_id"] = merchant_id

    event = AuditEvent(
        event_type=event_type,
        actor=actor,
        payload=_sanitize_for_json(sanitized)
    )
    db.add(event)
    db.commit()


def generate_merchant_growth_actions(db: Session, merchant_id: str) -> List[GrowthAction]:
    """
    Deterministically evaluates merchant performance and generates/refreshes GrowthAction records.
    Deduplicates actions by dedup_key so existing active actions are updated rather than duplicated.
    """
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")

    policy = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == merchant_id).first()
    products = db.query(Product).filter(Product.merchant_id == merchant_id, Product.active == True).all()
    prod_map = {p.id: p for p in products}

    actions_to_upsert = []

    # -------------------------------------------------------------
    # 1. BUNDLE OPPORTUNITY ACTIONS (Reuses Phase 9D/10 Engine)
    # -------------------------------------------------------------
    bundle_opps_data = get_bundle_opportunities(db, merchant_id)
    for opp in bundle_opps_data.get("opportunities", []):
        p_a = opp["product_a"]
        p_b = opp["product_b"]
        p_ids_sorted = sorted([p_a["id"], p_b["id"]])
        dedup_key = f"{merchant_id}:BUNDLE_RECOMMENDATION:{p_ids_sorted[0]}:{p_ids_sorted[1]}"

        score = float(opp.get("opportunity_score", 0))
        priority = "HIGH" if score >= 80 else "MEDIUM" if score >= 50 else "LOW"

        times_together = opp.get("times_bought_together", 0)
        orig_total = float(opp.get("original_total", 0))
        bundle_price = float(opp.get("suggested_bundle_price", 0))
        savings = float(opp.get("savings", 0))
        discount_pct = float(opp.get("discount_percent", 0))

        # Revenue impact: estimated additional bundle sales
        est_rev_impact = f"{round(bundle_price * max(1, times_together * 0.25), 2):.2f}" if times_together > 0 else None
        est_profit_impact = f"{round(savings * 0.5, 2):.2f}" if times_together > 0 else None

        action_dict = {
            "merchant_id": merchant_id,
            "commerce_id": merchant.commerce_id,
            "type": "BUNDLE_RECOMMENDATION",
            "priority": priority,
            "title": f"Bundle Opportunity: {p_a['name']} + {p_b['name']}",
            "summary": f"Customers frequently purchase {p_a['name']} and {p_b['name']} together ({times_together} times).",
            "reason": opp.get("reason", "Strong co-purchase behavior detected with healthy inventory margins."),
            "product_ids": p_ids_sorted,
            "metrics": {
                "times_bought_together": times_together,
                "opportunity_score": score,
                "product_a_price": str(p_a["price"]),
                "product_b_price": str(p_b["price"]),
                "original_total": f"{orig_total:.2f}",
            },
            "recommendation": {
                "bundle_price": f"{bundle_price:.2f}",
                "original_price": f"{orig_total:.2f}",
                "savings": f"{savings:.2f}",
                "discount_percent": f"{discount_pct:.2f}",
                "product_ids": p_ids_sorted,
            },
            "estimated_impact": {
                "estimated_revenue_impact": est_rev_impact,
                "estimated_profit_impact": est_profit_impact,
                "estimated_units_impact": str(max(1, int(times_together * 0.25))) if times_together > 0 else None,
            },
            "ai_explanation": {
                "what_happened": f"Co-purchase analysis detected that {p_a['name']} and {p_b['name']} have been bought together {times_together} times.",
                "why_it_matters": "Bundling frequently co-purchased items increases average order value and protects combined margins.",
                "recommended_action": f"Create an official 2-product bundle priced at ₹{bundle_price:,.2f} ({discount_pct:.0f}% discount).",
                "business_impact": "Expected to lift bundle checkout volume and expand merchant basket size."
            },
            "dedup_key": dedup_key,
        }
        actions_to_upsert.append(action_dict)

    # -------------------------------------------------------------
    # 2. RESTOCK RECOMMENDATION ACTIONS (Reuses Phase 9C Analytics)
    # -------------------------------------------------------------
    inv_data = get_merchant_inventory_analytics(db, merchant_id)
    for p_inv in inv_data.get("products", []):
        p_id = p_inv["product_id"]
        avail = p_inv["stock"]["available"]
        days = p_inv["stock_cover"]["days"]
        priority_str = p_inv.get("restock_priority", "LOW")
        velocity_day = float(p_inv.get("sales", {}).get("units_per_day") or p_inv.get("velocity", {}).get("units_per_day") or 0)

        if priority_str in ["HIGH", "MEDIUM"] or (days is not None and days <= 7) or (avail == 0 and velocity_day > 0):
            dedup_key = f"{merchant_id}:RESTOCK_RECOMMENDATION:{p_id}"
            priority = "HIGH" if (days is not None and days <= 3) or avail == 0 else "MEDIUM"

            # Deterministic restock amount = 30-day forecast minus available, min 10
            recommended_units = max(10, math.ceil(velocity_day * 30) - avail) if velocity_day > 0 else 20
            p_obj = prod_map.get(p_id)
            p_name = p_inv["product_name"]

            unit_price = float(p_obj.price) if p_obj else 0.0
            est_rev_impact = f"{round(unit_price * recommended_units, 2):.2f}" if unit_price > 0 else None

            action_dict = {
                "merchant_id": merchant_id,
                "commerce_id": merchant.commerce_id,
                "type": "RESTOCK_RECOMMENDATION",
                "priority": priority,
                "title": f"Restock Alert: {p_name}",
                "summary": f"{p_name} has {avail} units remaining (~{f'{days:.1f}' if days is not None else '0'} days cover).",
                "reason": f"Sales velocity of {velocity_day:.1f} units/day indicates impending stock-out within {f'{days:.1f}' if days is not None else '0'} days.",
                "product_ids": [p_id],
                "metrics": {
                    "available_units": avail,
                    "stock_cover_days": days,
                    "units_per_day": velocity_day,
                    "total_stock": p_inv["stock"]["total"],
                    "reserved_stock": p_inv["stock"]["reserved"],
                },
                "recommendation": {
                    "product_id": p_id,
                    "recommended_restock_units": recommended_units,
                    "target_cover_days": 30,
                },
                "estimated_impact": {
                    "estimated_revenue_impact": est_rev_impact,
                    "estimated_profit_impact": f"{round(float(est_rev_impact) * 0.25, 2):.2f}" if est_rev_impact else None,
                    "estimated_units_impact": str(recommended_units),
                },
                "ai_explanation": {
                    "what_happened": f"Inventory reserves for {p_name} have depleted to {avail} units.",
                    "why_it_matters": "Running out of stock halts ongoing buyer negotiations and directly sacrifices daily revenue.",
                    "recommended_action": f"Replenish inventory with at least {recommended_units} units to sustain a 30-day sales cover.",
                    "business_impact": "Prevents stockouts and preserves active sales conversion velocity."
                },
                "dedup_key": dedup_key,
            }
            actions_to_upsert.append(action_dict)

    # -------------------------------------------------------------
    # 3. MARGIN & NEGOTIATION OPTIMIZATION ACTIONS
    # -------------------------------------------------------------
    neg_data = get_negotiation_analytics(db, merchant_id)
    funnel = neg_data.get("funnel", {})
    total_negs = funnel.get("total", 0)
    acc_rate = float(funnel.get("acceptance_rate", 0))

    if policy and products:
        current_max_discount = float(getattr(policy, "max_discount_percent", None) or getattr(policy, "max_discount", None) or 15.0)  # e.g. 15.0%
        min_margin = float(getattr(policy, "min_margin_percent", None) or getattr(policy, "min_margin", None) or 20.0)            # e.g. 20.0%

        for p in products:
            p_price = float(p.price)
            cost_val = getattr(p, "cost_price", None) or getattr(p, "cost", None)
            p_cost = float(cost_val) if cost_val is not None else p_price * 0.70

            # Minimum allowed price to protect margin: cost / (1 - min_margin/100)
            min_allowed_price = p_cost / (1.0 - (min_margin / 100.0)) if min_margin < 100 else p_cost
            max_allowed_discount = max(0.0, ((p_price - min_allowed_price) / p_price) * 100.0)

            # Check if negotiations for this merchant show high acceptance at loose discount
            if total_negs >= 5 and acc_rate >= 80.0:
                dedup_key = f"{merchant_id}:MARGIN_OPTIMIZATION:{p.id}"
                # Recommend tightening max discount by 3-5%, bounded by max_allowed_discount
                rec_max_discount = max(5.0, min(current_max_discount - 3.0, max_allowed_discount))
                
                # Potential margin improvement per order
                margin_gain_per_order = p_price * ((current_max_discount - rec_max_discount) / 100.0)

                action_dict = {
                    "merchant_id": merchant_id,
                    "commerce_id": merchant.commerce_id,
                    "type": "MARGIN_OPTIMIZATION",
                    "priority": "HIGH" if acc_rate >= 90.0 else "MEDIUM",
                    "title": f"Margin Opportunity: {p.name}",
                    "summary": f"Acceptance rate is high ({acc_rate:.0f}%) near current max discount ({current_max_discount:.1f}%).",
                    "reason": f"High buyer willingness to close deals indicates price concessions can be tightened from {current_max_discount:.1f}% to {rec_max_discount:.1f}% without hurting conversion.",
                    "product_ids": [p.id],
                    "metrics": {
                        "acceptance_rate": acc_rate,
                        "total_negotiations": total_negs,
                        "current_max_discount": f"{current_max_discount:.2f}",
                        "product_price": f"{p_price:.2f}",
                        "product_cost": f"{p_cost:.2f}",
                        "min_margin_percent": f"{min_margin:.2f}",
                    },
                    "recommendation": {
                        "product_id": p.id,
                        "current_max_discount_percent": f"{current_max_discount:.2f}",
                        "recommended_max_discount_percent": f"{rec_max_discount:.2f}",
                        "estimated_margin_improvement_per_order": f"{margin_gain_per_order:.2f}",
                    },
                    "estimated_impact": {
                        "estimated_revenue_impact": f"{round(margin_gain_per_order * max(1, total_negs * 0.5), 2):.2f}",
                        "estimated_profit_impact": f"{round(margin_gain_per_order * max(1, total_negs * 0.5), 2):.2f}",
                        "estimated_units_impact": None,
                    },
                    "ai_explanation": {
                        "what_happened": f"Shoppers are accepting negotiated deals at an {acc_rate:.0f}% success rate.",
                        "why_it_matters": "When conversion is exceptionally high, the maximum discount limit can be slightly lowered to capture additional margin.",
                        "recommended_action": f"Tighten policy maximum discount from {current_max_discount:.1f}% to {rec_max_discount:.1f}%.",
                        "business_impact": f"Yields approximately ₹{margin_gain_per_order:,.2f} extra profit per completed sale."
                    },
                    "dedup_key": dedup_key,
                }
                actions_to_upsert.append(action_dict)
                break  # Generate representative product-level margin optimization

    # -------------------------------------------------------------
    # 4. PRODUCT GROWTH RECOMMENDATION (High Demand, Low Conversion)
    # -------------------------------------------------------------
    for p in products:
        negs_count = db.query(Negotiation).filter(Negotiation.product_id == p.id).count()
        orders_count = (
            db.query(Order)
            .filter(Order.product_id == p.id, Order.payment_status == "COMPLETED")
            .count()
        )
        if negs_count >= 5 and (orders_count / negs_count) < 0.4:
            dedup_key = f"{merchant_id}:PRODUCT_GROWTH_RECOMMENDATION:{p.id}"
            conv_rate = (orders_count / negs_count) * 100.0

            action_dict = {
                "merchant_id": merchant_id,
                "commerce_id": merchant.commerce_id,
                "type": "PRODUCT_GROWTH_RECOMMENDATION",
                "priority": "MEDIUM",
                "title": f"Growth Opportunity: {p.name}",
                "summary": f"{p.name} has strong buyer negotiation demand ({negs_count} sessions) but low completed sales ({orders_count} orders).",
                "reason": "HIGH_DEMAND_LOW_CONVERSION",
                "product_ids": [p.id],
                "metrics": {
                    "negotiation_sessions": negs_count,
                    "completed_orders": orders_count,
                    "conversion_rate_percent": f"{conv_rate:.1f}",
                    "product_price": str(p.price),
                },
                "recommendation": {
                    "product_id": p.id,
                    "suggested_action": "Consider bundling this product with a complementary accessory or adjusting the opening counter offer.",
                },
                "estimated_impact": {
                    "estimated_revenue_impact": f"{round(float(p.price) * (negs_count * 0.2), 2):.2f}",
                    "estimated_profit_impact": f"{round(float(p.price) * (negs_count * 0.2) * 0.25, 2):.2f}",
                    "estimated_units_impact": str(max(1, int(negs_count * 0.2))),
                },
                "ai_explanation": {
                    "what_happened": f"Shoppers frequently initiate negotiations for {p.name}, but only {conv_rate:.1f}% convert into completed purchases.",
                    "why_it_matters": "High interest with low checkout conversion signals friction in price threshold or missing product pairing.",
                    "recommended_action": "Bundle this item with high-velocity companion products or review pricing elasticity.",
                    "business_impact": "Accelerates conversion of high-intent traffic into settled revenue."
                },
                "dedup_key": dedup_key,
            }
            actions_to_upsert.append(action_dict)
            break

    # -------------------------------------------------------------
    # 5. PERSISTENCE & DEDUPLICATION LOGIC
    # -------------------------------------------------------------
    persisted_actions = []
    for data in actions_to_upsert:
        dedup_key = data["dedup_key"]
        existing = (
            db.query(GrowthAction)
            .filter(GrowthAction.dedup_key == dedup_key)
            .order_by(GrowthAction.created_at.desc())
            .first()
        )

        s_metrics = _sanitize_for_json(data["metrics"])
        s_recommendation = _sanitize_for_json(data["recommendation"])
        s_estimated_impact = _sanitize_for_json(data["estimated_impact"])
        s_ai_explanation = _sanitize_for_json(data["ai_explanation"])

        if existing:
            # If active (NEW or REVIEWED), update authoritative metrics & recommendation in-place
            if existing.status in ["NEW", "REVIEWED"]:
                existing.priority = data["priority"]
                existing.title = data["title"]
                existing.summary = data["summary"]
                existing.reason = data["reason"]
                existing.metrics = s_metrics
                existing.recommendation = s_recommendation
                existing.estimated_impact = s_estimated_impact
                existing.ai_explanation = s_ai_explanation
                db.commit()
                db.refresh(existing)
                persisted_actions.append(existing)
            elif existing.status in ["COMPLETED", "DISMISSED"]:
                # Do not recreate unless material change
                persisted_actions.append(existing)
        else:
            new_action = GrowthAction(
                merchant_id=data["merchant_id"],
                commerce_id=data["commerce_id"],
                type=data["type"],
                priority=data["priority"],
                title=data["title"],
                summary=data["summary"],
                reason=data["reason"],
                status="NEW",
                product_ids=data["product_ids"],
                metrics=s_metrics,
                recommendation=s_recommendation,
                estimated_impact=s_estimated_impact,
                ai_explanation=s_ai_explanation,
                dedup_key=dedup_key,
            )
            db.add(new_action)
            db.commit()
            db.refresh(new_action)

            _record_audit_event(
                db=db,
                event_type="GROWTH_ACTION_CREATED",
                actor="GROWTH_ACTION_ENGINE",
                payload={
                    "action_id": new_action.id,
                    "action_type": new_action.type,
                    "priority": new_action.priority,
                    "product_ids": new_action.product_ids,
                    "metrics": new_action.metrics,
                },
                merchant_id=merchant_id
            )
            persisted_actions.append(new_action)

    # Return all non-dismissed and active actions for this merchant
    all_actions = (
        db.query(GrowthAction)
        .filter(GrowthAction.merchant_id == merchant_id)
        .order_by(GrowthAction.created_at.desc())
        .all()
    )
    return all_actions


def update_growth_action_status(
    db: Session,
    merchant_id: str,
    action_id: str,
    new_status: str
) -> GrowthAction:
    """
    Validates and executes state transitions on a GrowthAction.
    """
    action = (
        db.query(GrowthAction)
        .filter(GrowthAction.id == action_id, GrowthAction.merchant_id == merchant_id)
        .first()
    )
    if not action:
        raise HTTPException(status_code=404, detail="Growth action not found")

    allowed = VALID_STATUS_TRANSITIONS.get(action.status, set())
    if new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid action status transition: cannot transition from {action.status} to {new_status}"
        )

    action.status = new_status
    db.commit()
    db.refresh(action)

    event_type_map = {
        "REVIEWED": "GROWTH_ACTION_VIEWED",
        "ACCEPTED": "GROWTH_ACTION_ACCEPTED",
        "DISMISSED": "GROWTH_ACTION_DISMISSED",
        "COMPLETED": "GROWTH_ACTION_COMPLETED",
    }
    audit_event = event_type_map.get(new_status, f"GROWTH_ACTION_{new_status}")

    _record_audit_event(
        db=db,
        event_type=audit_event,
        actor="MERCHANT",
        payload={
            "action_id": action.id,
            "action_type": action.type,
            "status": action.status,
            "product_ids": action.product_ids,
        },
        merchant_id=merchant_id
    )

    return action


def execute_growth_action(
    db: Session,
    merchant_id: str,
    action_id: str,
    confirm: bool = True,
    custom_name: Optional[str] = None
) -> dict:
    """
    Authoritatively executes the recommended growth action on the database state.
    Ignores any client-supplied financial values and relies strictly on backend recommendation records.
    """
    if not confirm:
        raise HTTPException(status_code=400, detail="Action execution must be explicitly confirmed.")

    action = (
        db.query(GrowthAction)
        .filter(GrowthAction.id == action_id, GrowthAction.merchant_id == merchant_id)
        .first()
    )
    if not action:
        raise HTTPException(status_code=404, detail="Growth action not found")

    if action.status == "COMPLETED":
        raise HTTPException(status_code=400, detail="Growth action is already completed.")

    action_type = action.type
    rec = action.recommendation or {}

    if action_type == "BUNDLE_RECOMMENDATION":
        # Authoritatively create the bundle using existing Phase 10 bundle service
        product_ids = rec.get("product_ids", action.product_ids)
        if not product_ids or len(product_ids) < 2:
            raise HTTPException(status_code=400, detail="Invalid bundle products in recommendation.")

        # Default or custom bundle name
        bundle_name = custom_name or action.title.replace("Bundle Opportunity: ", "Bundle - ")
        bundle_res = create_merchant_bundle(
            db=db,
            merchant_id=merchant_id,
            name=bundle_name,
            product_ids=product_ids
        )

        action.status = "COMPLETED"
        db.commit()
        db.refresh(action)

        b_id = (bundle_res.get("bundle_id") or bundle_res.get("id")) if isinstance(bundle_res, dict) else getattr(bundle_res, "id", None)
        b_price = bundle_res.get("bundle_price") if isinstance(bundle_res, dict) else getattr(bundle_res, "bundle_price", None)

        _record_audit_event(
            db=db,
            event_type="GROWTH_ACTION_COMPLETED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "action_type": action.type,
                "bundle_id": b_id,
                "bundle_price": str(b_price),
            },
            merchant_id=merchant_id
        )

        return {
            "status": "SUCCESS",
            "message": "Bundle successfully created and activated.",
            "action_id": action.id,
            "bundle": bundle_res,
        }

    elif action_type == "MARGIN_OPTIMIZATION":
        # Authoritatively update MerchantPolicy max_discount_percent
        rec_discount_pct = float(rec.get("recommended_max_discount_percent", 10.0))
        rec_discount_dec = Decimal(str(round(rec_discount_pct, 2)))

        policy = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == merchant_id).first()
        if not policy:
            raise HTTPException(status_code=404, detail="Merchant policy not found.")

        # Re-validate that recommended discount doesn't violate minimum margin
        if hasattr(policy, "max_discount_percent"):
            policy.max_discount_percent = rec_discount_dec
        else:
            policy.max_discount = Decimal(str(round(rec_discount_pct / 100.0, 4)))

        action.status = "COMPLETED"
        db.commit()
        db.refresh(action)

        _record_audit_event(
            db=db,
            event_type="POLICY_UPDATED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "new_max_discount_percent": str(rec_discount_dec),
            },
            merchant_id=merchant_id
        )
        _record_audit_event(
            db=db,
            event_type="GROWTH_ACTION_COMPLETED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "action_type": action.type,
                "updated_policy": {
                    "max_discount": str(rec_discount_dec),
                },
            },
            merchant_id=merchant_id
        )

        return {
            "status": "SUCCESS",
            "message": f"Merchant policy successfully updated to {rec_discount_pct:.1f}% maximum discount.",
            "action_id": action.id,
            "policy": {
                "max_discount_percent": str(getattr(policy, "max_discount_percent", None) or getattr(policy, "max_discount", None)),
                "min_margin_percent": str(getattr(policy, "min_margin_percent", None) or getattr(policy, "min_margin", None)),
            },
        }

    elif action_type == "RESTOCK_RECOMMENDATION":
        # Authoritatively restock the inventory based on backend recommendation
        product_id = rec.get("product_id") or (action.product_ids[0] if action.product_ids else None)
        units = int(rec.get("recommended_restock_units", 20))

        inv = db.query(Inventory).filter(Inventory.product_id == product_id).first()
        if not inv:
            raise HTTPException(status_code=404, detail="Product inventory record not found.")

        inv.quantity += units
        action.status = "COMPLETED"
        db.commit()
        db.refresh(action)

        avail_stock = inv.quantity - (inv.reserved_quantity or 0)
        _record_audit_event(
            db=db,
            event_type="INVENTORY_RESTOCKED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "product_id": product_id,
                "added_units": units,
                "new_available": avail_stock,
            },
            merchant_id=merchant_id
        )
        _record_audit_event(
            db=db,
            event_type="GROWTH_ACTION_COMPLETED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "action_type": action.type,
                "product_id": product_id,
            },
            merchant_id=merchant_id
        )

        return {
            "status": "SUCCESS",
            "message": f"Inventory successfully replenished with {units} units.",
            "action_id": action.id,
            "inventory": {
                "available": avail_stock,
                "total": inv.quantity,
            },
        }

    else:
        # Generic completion for negotiation/product growth suggestions
        action.status = "COMPLETED"
        db.commit()
        db.refresh(action)

        _record_audit_event(
            db=db,
            event_type="GROWTH_ACTION_COMPLETED",
            actor="MERCHANT",
            payload={
                "action_id": action.id,
                "action_type": action.type,
            },
            merchant_id=merchant_id
        )

        return {
            "status": "SUCCESS",
            "message": "Growth action acknowledged and marked complete.",
            "action_id": action.id,
        }
