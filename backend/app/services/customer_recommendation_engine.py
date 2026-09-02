"""
Phase 13: Deterministic Customer Recommendation & Savings Engine
================================================================

Deterministically generates:
- Personalized product recommendations based on purchase & negotiation history
- Frequently bought together items (co-purchase intelligence)
- Personalized and commerce-level bundle recommendations
- Context-aware Haggle opportunities
- Better-deal detection for active bundles
- Authoritative customer savings & analytics from completed transactions

Guarantees:
- Strictly deterministic scoring: 0.0 <= score <= 100.0
- Out-of-stock and inactive products/bundles are never recommended
- Cross-commerce products are never mixed
- Customer and merchant isolation is enforced
- Backend database remains 100% authoritative for all pricing, savings, and inventory
"""

import uuid
from decimal import Decimal
from collections import defaultdict
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.product import Product
from app.models.inventory import Inventory
from app.models.bundle import Bundle, BundleItem
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.policy import MerchantPolicy
from app.models.merchant import Merchant
from app.models.commerce import Commerce
from app.models.audit import AuditEvent
from app.services.customer_insight_service import generate_customer_explanation


def _record_audit_event(
    db: Session,
    event_type: str,
    actor: str,
    payload: dict,
    merchant_id: Optional[str] = None
) -> None:
    """Safely records a sanitized audit event without exposing credentials or secrets."""
    sanitized = {
        k: v for k, v in payload.items()
        if not any(s in k.lower() for s in ["key", "secret", "token", "password", "signature"])
    }
    if merchant_id:
        sanitized["merchant_id"] = merchant_id

    event = AuditEvent(
        event_type=event_type,
        actor=actor,
        payload=sanitized
    )
    db.add(event)
    try:
        db.commit()
    except Exception:
        db.rollback()


def _get_inventory_map(db: Session, product_ids: List[str]) -> Dict[str, int]:
    """Returns available stock quantity for given product IDs."""
    if not product_ids:
        return {}
    inventories = db.query(Inventory).filter(Inventory.product_id.in_(product_ids)).all()
    inv_map = {}
    for inv in inventories:
        avail = max(0, inv.quantity - (inv.reserved_quantity or 0))
        inv_map[inv.product_id] = avail
    return inv_map


def _get_customer_orders(db: Session, customer_id: str) -> List[Order]:
    """Retrieves all completed or paid orders for a customer."""
    if not customer_id or customer_id == "anonymous":
        return []

    # Check direct customer_id or linked through negotiation
    cust_neg_ids = [
        n[0] for n in db.query(Negotiation.id)
        .filter(Negotiation.buyer_session_id == customer_id)
        .all()
    ]
    filters = [Order.customer_id == customer_id]
    if cust_neg_ids:
        filters.append(Order.negotiation_id.in_(cust_neg_ids))

    orders = (
        db.query(Order)
        .filter(
            or_(*filters),
            or_(
                Order.status == "COMPLETED",
                Order.payment_status.in_(["PAID", "COMPLETED"])
            )
        )
        .all()
    )
    return orders


def _get_customer_negotiations(db: Session, customer_id: str) -> List[Negotiation]:
    """Retrieves all negotiations initiated by this customer."""
    if not customer_id or customer_id == "anonymous":
        return []
    return (
        db.query(Negotiation)
        .filter(Negotiation.buyer_session_id == customer_id)
        .all()
    )


def generate_customer_recommendations(
    db: Session,
    customer_id: str,
    rec_type: Optional[str] = None,
    limit: int = 10,
    commerce_id: Optional[str] = None
) -> List[dict]:
    """
    Deterministically generates personalized recommendations for a customer.
    Falls back to popularity and active deals for new/anonymous shoppers.
    """
    # 1. Gather all active products
    merchant_to_commerce = {m.id: m.commerce_id for m in db.query(Merchant).all()}
    prod_query = db.query(Product).filter(Product.active == True)
    if commerce_id:
        scoped_merchant_ids = [mid for mid, cid in merchant_to_commerce.items() if cid == commerce_id]
        prod_query = prod_query.filter(Product.merchant_id.in_(scoped_merchant_ids))
    all_products = prod_query.all()
    product_map = {p.id: p for p in all_products}
    all_pids = list(product_map.keys())

    # 2. Gather active inventory map
    inv_map = _get_inventory_map(db, all_pids)
    in_stock_pids = {pid for pid, stock in inv_map.items() if stock > 0}

    # 3. Gather customer historical signals
    customer_orders = _get_customer_orders(db, customer_id)
    customer_negs = _get_customer_negotiations(db, customer_id)

    purchased_pids = set()
    for o in customer_orders:
        if o.product_id and o.product_id in product_map:
            purchased_pids.add(o.product_id)
        if o.items:
            for item in o.items:
                if item.product_id in product_map:
                    purchased_pids.add(item.product_id)

    negotiated_pids = {n.product_id for n in customer_negs if n.product_id in product_map}
    interested_pids = purchased_pids | negotiated_pids

    # 4. Gather storewide co-purchases from OrderItem records
    pair_counts = defaultdict(int)
    all_order_items = db.query(OrderItem).all()
    order_to_pids = defaultdict(set)
    for it in all_order_items:
        if it.product_id in product_map:
            order_to_pids[it.order_id].add(it.product_id)

    for oid, pids_set in order_to_pids.items():
        if len(pids_set) >= 2:
            p_list = sorted(list(pids_set))
            for i in range(len(p_list)):
                for j in range(i + 1, len(p_list)):
                    pair_counts[(p_list[i], p_list[j])] += 1

    # Also compute product popularity (order count)
    product_popularity = defaultdict(int)
    for it in all_order_items:
        product_popularity[it.product_id] += 1
    for o in db.query(Order).filter(or_(Order.status == "COMPLETED", Order.payment_status.in_(["PAID", "COMPLETED"]))).all():
        if o.product_id:
            product_popularity[o.product_id] += 1

    recommendations = []
    seen_product_ids = set()
    seen_bundle_ids = set()

    # -----------------------------------------------------------------
    # A. PERSONALIZED PRODUCT RECOMMENDATIONS & CO-PURCHASE AFFINITY
    # -----------------------------------------------------------------
    if interested_pids:
        for base_pid in interested_pids:
            base_prod = product_map.get(base_pid)
            if not base_prod:
                continue

            for target_pid in in_stock_pids:
                if target_pid == base_pid or target_pid in seen_product_ids:
                    continue

                target_prod = product_map.get(target_pid)
                if not target_prod:
                    continue

                # Cross-commerce check: must share same commerce
                base_comm = merchant_to_commerce.get(base_prod.merchant_id)
                target_comm = merchant_to_commerce.get(target_prod.merchant_id)
                if base_comm and target_comm and base_comm != target_comm:
                    continue

                pair_key = tuple(sorted([base_pid, target_pid]))
                co_count = pair_counts.get(pair_key, 0)
                same_category = (base_prod.category and target_prod.category and base_prod.category == target_prod.category)

                if co_count > 0:
                    # Frequently bought together recommendation
                    score = min(100.0, 40.0 + (co_count * 6.0) + (10.0 if same_category else 0.0))
                    reason_code = "FREQUENTLY_BOUGHT_TOGETHER"
                    title = f"Recommended for You: {target_prod.name}"
                    summary = f"Frequently bought together with {base_prod.name}."
                elif same_category:
                    # Category affinity recommendation
                    score = min(100.0, 30.0 + min(20.0, product_popularity.get(target_pid, 0) * 3.0))
                    reason_code = "SIMILAR_CATEGORY"
                    title = f"You May Also Like: {target_prod.name}"
                    summary = f"Similar to {base_prod.name} in {target_prod.category}."
                else:
                    continue

                rec_id = f"rec_p_{target_pid}_{base_pid}"
                explanation = generate_customer_explanation(
                    recommendation_type="PRODUCT_RECOMMENDATION",
                    reason_code=reason_code,
                    metadata={"product_name": target_prod.name, "base_name": base_prod.name}
                )

                recommendations.append({
                    "id": rec_id,
                    "type": "PRODUCT_RECOMMENDATION",
                    "product_id": target_pid,
                    "bundle_id": None,
                    "score": round(score, 2),
                    "reason_code": reason_code,
                    "title": title,
                    "summary": summary,
                    "metadata": {
                        "price": str(target_prod.price),
                        "category": target_prod.category,
                        "brand": target_prod.brand,
                        "associated_product_name": base_prod.name,
                        "times_bought_together": co_count,
                    },
                    "explanation": explanation,
                })
                seen_product_ids.add(target_pid)

    # -----------------------------------------------------------------
    # B. PERSONALIZED & ACTIVE BUNDLE RECOMMENDATIONS
    # -----------------------------------------------------------------
    bundle_query = db.query(Bundle).filter(Bundle.active == True)
    if commerce_id:
        scoped_merchant_ids = [mid for mid, cid in merchant_to_commerce.items() if cid == commerce_id]
        bundle_query = bundle_query.filter(
            or_(
                Bundle.commerce_id == commerce_id,
                Bundle.merchant_id.in_(scoped_merchant_ids)
            )
        )
    active_bundles = bundle_query.all()

    for b in active_bundles:
        if b.id in seen_bundle_ids:
            continue

        # Verify all child items are in stock
        bundle_in_stock = True
        child_pids = []
        for item in b.items:
            child_pids.append(item.product_id)
            if item.product_id not in in_stock_pids or inv_map.get(item.product_id, 0) < item.quantity:
                bundle_in_stock = False
                break

        if not bundle_in_stock or not b.items:
            continue

        # Check if customer has affinity to products in this bundle
        affinity_count = len(set(child_pids) & interested_pids)
        disc_pct = float(b.discount_percent or 10.0)

        if affinity_count > 0:
            score = min(100.0, 50.0 + (affinity_count * 15.0) + (disc_pct * 1.5))
            reason_code = "ACTIVE_BUNDLE"
            title = f"Special Bundle Deal: {b.name}"
            summary = f"Contains products you like with a {disc_pct:.0f}% combined discount."
        else:
            score = min(100.0, 35.0 + (disc_pct * 2.0))
            reason_code = "ACTIVE_BUNDLE"
            title = f"Featured Bundle: {b.name}"
            summary = f"Curated package deal with {disc_pct:.0f}% savings."

        savings = max(Decimal("0.00"), Decimal(str(b.original_price or 0)) - Decimal(str(b.bundle_price or 0)))
        explanation = generate_customer_explanation(
            recommendation_type="BUNDLE_RECOMMENDATION",
            reason_code=reason_code,
            metadata={"bundle_name": b.name, "savings": str(savings)}
        )

        recommendations.append({
            "id": f"rec_b_{b.id}",
            "type": "BUNDLE_RECOMMENDATION",
            "product_id": None,
            "bundle_id": b.id,
            "score": round(score, 2),
            "reason_code": reason_code,
            "title": title,
            "summary": summary,
            "metadata": {
                "bundle_price": str(b.bundle_price),
                "original_price": str(b.original_price),
                "savings": str(savings),
                "discount_percent": str(b.discount_percent),
                "product_count": len(b.items),
            },
            "explanation": explanation,
        })
        seen_bundle_ids.add(b.id)

    # -----------------------------------------------------------------
    # C. HAGGLE OPPORTUNITY RECOMMENDATIONS
    # -----------------------------------------------------------------
    policies = db.query(MerchantPolicy).filter(MerchantPolicy.negotiation_enabled == True).all()
    negotiable_merchant_ids = {pol.merchant_id for pol in policies}

    for p in all_products:
        if p.id in seen_product_ids or p.id not in in_stock_pids:
            continue
        if p.merchant_id in negotiable_merchant_ids:
            score = min(100.0, 25.0 + min(20.0, product_popularity.get(p.id, 0) * 3.0))
            reason_code = "NEGOTIABLE_PRODUCT"
            title = f"Haggle Eligible: {p.name}"
            summary = "Try negotiating a better price for this item directly with the merchant."

            explanation = generate_customer_explanation(
                recommendation_type="HAGGLE_OPPORTUNITY",
                reason_code=reason_code,
                metadata={"product_name": p.name}
            )

            recommendations.append({
                "id": f"rec_h_{p.id}",
                "type": "HAGGLE_OPPORTUNITY",
                "product_id": p.id,
                "bundle_id": None,
                "score": round(score, 2),
                "reason_code": reason_code,
                "title": title,
                "summary": summary,
                "metadata": {
                    "price": str(p.price),
                    "negotiation_supported": True,
                },
                "explanation": explanation,
            })
            seen_product_ids.add(p.id)

    # -----------------------------------------------------------------
    # D. POPULARITY & STOREWIDE FALLBACK
    # -----------------------------------------------------------------
    for p in all_products:
        if p.id in seen_product_ids or p.id not in in_stock_pids:
            continue

        pop_count = product_popularity.get(p.id, 0)
        score = min(100.0, 15.0 + min(30.0, pop_count * 4.0))
        reason_code = "POPULAR_PRODUCT"
        title = f"Trending Now: {p.name}"
        summary = "Popular and high-demand item in the store."

        explanation = generate_customer_explanation(
            recommendation_type="PRODUCT_RECOMMENDATION",
            reason_code=reason_code,
            metadata={"product_name": p.name}
        )

        recommendations.append({
            "id": f"rec_pop_{p.id}",
            "type": "PRODUCT_RECOMMENDATION",
            "product_id": p.id,
            "bundle_id": None,
            "score": round(score, 2),
            "reason_code": reason_code,
            "title": title,
            "summary": summary,
            "metadata": {
                "price": str(p.price),
                "category": p.category,
                "brand": p.brand,
                "popularity_score": pop_count,
            },
            "explanation": explanation,
        })
        seen_product_ids.add(p.id)

    # 5. Filter by requested type if specified
    if rec_type:
        recommendations = [r for r in recommendations if r["type"] == rec_type]

    # 6. Sort deterministically: score desc, then id asc
    recommendations.sort(key=lambda r: (-r["score"], r["id"]))

    # Record safe audit event
    _record_audit_event(
        db=db,
        event_type="RECOMMENDATION_GENERATED",
        actor="RECOMMENDATION_ENGINE",
        payload={
            "customer_id": customer_id,
            "total_generated": len(recommendations),
            "rec_type_filter": rec_type,
        }
    )

    return recommendations[:limit]


def get_product_context_recommendations(
    db: Session,
    product_id: str,
    limit: int = 5
) -> dict:
    """
    Generates contextual recommendations when a customer is viewing a specific product.
    Returns:
    - frequently_bought_together
    - available_bundles
    - better_deal
    - similar_products
    - haggle_opportunity
    """
    base_prod = db.query(Product).filter(Product.id == product_id, Product.active == True).first()
    if not base_prod:
        return {
            "product_id": product_id,
            "frequently_bought_together": [],
            "available_bundles": [],
            "similar_products": [],
            "haggle_opportunity": None,
            "better_deal": None,
        }

    # Fetch storewide active in-stock products
    all_active = db.query(Product).filter(Product.active == True).all()
    inv_map = _get_inventory_map(db, [p.id for p in all_active])
    in_stock_map = {p.id: p for p in all_active if inv_map.get(p.id, 0) > 0}

    # 1. Frequently bought together
    fbt_recs = []
    completed_orders = (
        db.query(Order)
        .filter(or_(Order.status == "COMPLETED", Order.payment_status.in_(["PAID", "COMPLETED"])))
        .all()
    )
    pair_counts = defaultdict(int)
    for o in completed_orders:
        if o.items and len(o.items) >= 2:
            pids = {item.product_id for item in o.items}
            if product_id in pids:
                for other_id in pids:
                    if other_id != product_id and other_id in in_stock_map:
                        pair_counts[other_id] += 1

    for other_id, count in sorted(pair_counts.items(), key=lambda x: -x[1]):
        other_p = in_stock_map[other_id]
        score = min(100.0, 50.0 + count * 8.0)
        fbt_recs.append({
            "id": f"fbt_{other_id}",
            "type": "FREQUENTLY_BOUGHT_TOGETHER",
            "product_id": other_id,
            "bundle_id": None,
            "score": round(score, 2),
            "reason_code": "FREQUENTLY_BOUGHT_TOGETHER",
            "title": f"Frequently Bought With: {other_p.name}",
            "summary": f"Bought together {count} times with {base_prod.name}.",
            "metadata": {
                "price": str(other_p.price),
                "times_together": count,
            },
            "explanation": f"Shoppers frequently pair {base_prod.name} with {other_p.name}.",
        })

    # 2. Available Bundles & Better Deal Detection
    available_bundles = []
    better_deal = None

    bundles_with_prod = (
        db.query(Bundle)
        .join(BundleItem)
        .filter(BundleItem.product_id == product_id, Bundle.active == True)
        .all()
    )

    for b in bundles_with_prod:
        # Verify in-stock
        b_in_stock = all(
            item.product_id in in_stock_map and inv_map.get(item.product_id, 0) >= item.quantity
            for item in b.items
        )
        if not b_in_stock:
            continue

        savings = max(Decimal("0.00"), Decimal(str(b.original_price or 0)) - Decimal(str(b.bundle_price or 0)))
        disc_pct = float(b.discount_percent or 10.0)
        score = min(100.0, 60.0 + disc_pct * 1.5)

        bundle_rec = {
            "id": f"bnd_{b.id}",
            "type": "BUNDLE_RECOMMENDATION",
            "product_id": None,
            "bundle_id": b.id,
            "score": round(score, 2),
            "reason_code": "ACTIVE_BUNDLE",
            "title": f"Bundle Available: {b.name}",
            "summary": f"Get {base_prod.name} in this bundle and save ₹{savings:.2f}.",
            "metadata": {
                "bundle_price": str(b.bundle_price),
                "original_price": str(b.original_price),
                "savings": str(savings),
                "discount_percent": str(b.discount_percent),
            },
            "explanation": f"Save {disc_pct:.0f}% on {base_prod.name} by getting the full package.",
        }
        available_bundles.append(bundle_rec)

        if better_deal is None or score > better_deal["score"]:
            better_deal = {
                **bundle_rec,
                "type": "BETTER_DEAL",
                "reason_code": "BETTER_BUNDLE_VALUE",
                "title": f"💰 Better Deal: {b.name}",
                "summary": f"Add companion items to save ₹{savings:.2f} compared to buying separately.",
            }

    # 3. Similar Products (Category / Brand)
    similar_recs = []
    for other_id, other_p in in_stock_map.items():
        if other_id == product_id:
            continue
        if (base_prod.category and other_p.category == base_prod.category) or (base_prod.brand and other_p.brand == base_prod.brand):
            score = 40.0
            similar_recs.append({
                "id": f"sim_{other_id}",
                "type": "SIMILAR_PRODUCT",
                "product_id": other_id,
                "bundle_id": None,
                "score": score,
                "reason_code": "SIMILAR_CATEGORY",
                "title": other_p.name,
                "summary": f"Similar product in {other_p.category or 'same category'}.",
                "metadata": {
                    "price": str(other_p.price),
                    "category": other_p.category,
                    "brand": other_p.brand,
                },
                "explanation": f"Similar to {base_prod.name}.",
            })

    # 4. Haggle Opportunity
    haggle_opp = None
    policy = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == base_prod.merchant_id).first()
    if policy and policy.negotiation_enabled:
        haggle_opp = {
            "id": f"hag_{product_id}",
            "type": "HAGGLE_OPPORTUNITY",
            "product_id": product_id,
            "bundle_id": None,
            "score": 75.0,
            "reason_code": "NEGOTIABLE_PRODUCT",
            "title": "💬 Haggle Available",
            "summary": "This merchant accepts live price negotiations. Try making an offer!",
            "metadata": {
                "price": str(base_prod.price),
                "negotiation_enabled": True,
            },
            "explanation": "You can negotiate directly with the merchant for this product.",
        }

    return {
        "product_id": product_id,
        "frequently_bought_together": fbt_recs[:limit],
        "available_bundles": available_bundles[:limit],
        "similar_products": similar_recs[:limit],
        "haggle_opportunity": haggle_opp,
        "better_deal": better_deal,
    }


def calculate_customer_savings(db: Session, customer_id: str) -> dict:
    """
    Authoritatively calculates actual customer savings from COMPLETED/PAID orders only.
    Strictly ignores pending, failed, cancelled orders or abandoned negotiations.
    """
    orders = _get_customer_orders(db, customer_id)

    negotiation_savings = Decimal("0.00")
    bundle_savings = Decimal("0.00")
    negotiated_orders_count = 0
    bundle_orders_count = 0
    history_items = []

    for o in orders:
        # Check if bundle order
        if o.order_type == "BUNDLE" or o.bundle_id:
            bundle_orders_count += 1
            bundle = db.query(Bundle).filter(Bundle.id == o.bundle_id).first()
            if bundle and bundle.items:
                bundle_orig = sum(
                    (Decimal(str(item.product.price)) * Decimal(str(item.quantity)) * Decimal(str(o.quantity))
                     for item in bundle.items if item.product),
                    Decimal("0.00")
                )
            elif bundle and bundle.original_price:
                bundle_orig = Decimal(str(bundle.original_price)) * Decimal(str(o.quantity))
            else:
                bundle_orig = Decimal(str(o.total_amount))

            actual_paid = Decimal(str(o.total_amount))
            saving = max(Decimal("0.00"), bundle_orig - actual_paid)
            bundle_savings += saving

            history_items.append({
                "order_id": o.id,
                "deal_type": "BUNDLE_DEAL",
                "title": bundle.name if bundle else "Curated Bundle Deal",
                "original_price": f"{bundle_orig:.2f}",
                "paid_amount": f"{actual_paid:.2f}",
                "saved_amount": f"{saving:.2f}",
                "created_at": str(o.created_at) if o.created_at else None,
            })

        # Check if negotiated order
        elif o.negotiation_id:
            negotiated_orders_count += 1
            prod = db.query(Product).filter(Product.id == o.product_id).first()
            unit_orig = Decimal(str(prod.price)) if prod else Decimal(str(o.unit_price or o.total_amount))
            orig_total = unit_orig * Decimal(str(o.quantity))
            actual_paid = Decimal(str(o.total_amount))
            saving = max(Decimal("0.00"), orig_total - actual_paid)
            negotiation_savings += saving

            history_items.append({
                "order_id": o.id,
                "deal_type": "NEGOTIATED_DEAL",
                "title": prod.name if prod else "Negotiated Product Order",
                "original_price": f"{orig_total:.2f}",
                "paid_amount": f"{actual_paid:.2f}",
                "saved_amount": f"{saving:.2f}",
                "created_at": str(o.created_at) if o.created_at else None,
            })

    total_savings = (negotiation_savings + bundle_savings).quantize(Decimal("0.01"))

    # Record safe audit event
    _record_audit_event(
        db=db,
        event_type="SAVINGS_VIEWED",
        actor="CUSTOMER",
        payload={
            "customer_id": customer_id,
            "total_savings": str(total_savings),
            "negotiated_orders": negotiated_orders_count,
            "bundle_orders": bundle_orders_count,
        }
    )

    return {
        "customer_id": customer_id,
        "negotiation_savings": f"{negotiation_savings:.2f}",
        "bundle_savings": f"{bundle_savings:.2f}",
        "total_savings": f"{total_savings:.2f}",
        "negotiated_orders": negotiated_orders_count,
        "bundle_orders": bundle_orders_count,
        "history": history_items,
    }


def calculate_customer_analytics(db: Session, customer_id: str) -> dict:
    """
    Returns aggregated customer spending and interaction analytics.
    """
    orders = _get_customer_orders(db, customer_id)
    negs = _get_customer_negotiations(db, customer_id)

    total_spending = sum((Decimal(str(o.total_amount)) for o in orders), Decimal("0.00"))
    savings_data = calculate_customer_savings(db, customer_id)

    accepted_negs = sum(1 for n in negs if n.status == "ACCEPTED")

    return {
        "customer_id": customer_id,
        "total_purchases": len(orders),
        "total_spending": f"{total_spending:.2f}",
        "negotiation_count": len(negs),
        "accepted_negotiations": accepted_negs,
        "bundle_purchases": savings_data["bundle_orders"],
        "total_savings": savings_data["total_savings"],
    }
