"""
Deterministic Bundle Opportunity Detection Engine
===================================================

Identifies high-converting product pairs frequently purchased together,
calculates policy-compliant bundle pricing via the authoritative bundle_engine,
evaluates real-time inventory and negotiation demand, and computes explainable
opportunity scores.

Strictly deterministic — No LLM is involved in pricing or opportunity detection.
"""

from decimal import Decimal
from datetime import timedelta
from collections import defaultdict
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.order import Order
from app.models.inventory import Inventory
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.policy import MerchantPolicy
from app.services.bundle_engine import evaluate_bundle


DEFAULT_MIN_CO_PURCHASES = 3


def get_bundle_opportunities(
    db: Session,
    merchant_id: str,
    min_co_purchases: int = DEFAULT_MIN_CO_PURCHASES
) -> dict:
    """
    Detects and scores bundle opportunities for a merchant.
    Strictly isolated to products belonging to merchant_id.
    """
    # 1. Fetch merchant products
    products = (
        db.query(Product)
        .filter(Product.merchant_id == merchant_id, Product.active == True)
        .all()
    )
    product_map = {p.id: p for p in products}
    product_ids = list(product_map.keys())

    if len(product_ids) < 2:
        return {
            "merchant_id": merchant_id,
            "min_co_purchases": min_co_purchases,
            "total_opportunities": 0,
            "opportunities": []
        }

    # 2. Fetch merchant policy (or default fallback)
    policy = (
        db.query(MerchantPolicy)
        .filter(MerchantPolicy.merchant_id == merchant_id)
        .first()
    )
    if not policy:
        policy = MerchantPolicy(
            merchant_id=merchant_id,
            max_discount_percent=Decimal("15.00"),
            min_margin_percent=Decimal("18.00"),
            max_order_value=Decimal("50000.00"),
            bundle_enabled=True
        )

    # 3. Fetch inventory records
    inventories = (
        db.query(Inventory)
        .filter(Inventory.product_id.in_(product_ids))
        .all()
    )
    inventory_map = {inv.product_id: inv for inv in inventories}

    # 4. Fetch negotiations
    negotiations = (
        db.query(Negotiation)
        .filter(Negotiation.merchant_id == merchant_id)
        .all()
    )
    negs_by_product = defaultdict(list)
    session_to_product_ids = defaultdict(set)
    for n in negotiations:
        negs_by_product[n.product_id].append(n)
        if n.buyer_session_id and n.product_id:
            session_to_product_ids[n.buyer_session_id].add(n.product_id)

    # 5. Fetch completed/paid orders
    completed_orders = (
        db.query(Order)
        .filter(
            Order.merchant_id == merchant_id,
            (Order.status == "COMPLETED") | (Order.payment_status == "PAID")
        )
        .order_by(Order.created_at.asc())
        .all()
    )

    orders_by_product = defaultdict(list)
    for o in completed_orders:
        orders_by_product[o.product_id].append(o)

    # 6. Detect Co-Purchases
    # A co-purchase occurs when 2 distinct products are purchased together in the same session/checkout
    pair_counts = defaultdict(int)

    # Strategy A: Session grouping via Negotiation buyer_session_id
    order_negotiation_ids = [o.negotiation_id for o in completed_orders if o.negotiation_id]
    order_negs = {}
    if order_negotiation_ids:
        order_negs = {n.id: n for n in negotiations if n.id in order_negotiation_ids}

    session_completed_products = defaultdict(set)
    for o in completed_orders:
        if o.negotiation_id and o.negotiation_id in order_negs:
            neg = order_negs[o.negotiation_id]
            if neg.buyer_session_id:
                session_completed_products[neg.buyer_session_id].add(o.product_id)

    for session_id, p_ids in session_completed_products.items():
        p_list = sorted(list(p_ids))
        for i in range(len(p_list)):
            for j in range(i + 1, len(p_list)):
                pair_counts[(p_list[i], p_list[j])] += 1

    # Strategy B: Time-window clustering for orders placed together (e.g. cart checkout batches)
    # Group orders placed within a small delta (<= 60 seconds)
    if completed_orders:
        time_clusters = []
        curr_cluster = [completed_orders[0]]
        for o in completed_orders[1:]:
            prev_o = curr_cluster[-1]
            if o.created_at and prev_o.created_at:
                delta = abs((o.created_at - prev_o.created_at).total_seconds())
                if delta <= 60.0:
                    curr_cluster.append(o)
                else:
                    time_clusters.append(curr_cluster)
                    curr_cluster = [o]
            else:
                curr_cluster.append(o)
        if curr_cluster:
            time_clusters.append(curr_cluster)

        # For clusters that weren't captured by negotiation session IDs, count pairs
        for cluster in time_clusters:
            # If cluster items don't have negotiation session or to support standard cart checkout
            cluster_pids = sorted(list(set(o.product_id for o in cluster if o.product_id in product_map)))
            # If these orders did NOT have negotiation IDs (pure cart checkout), add them
            has_neg = any(o.negotiation_id for o in cluster)
            if not has_neg:
                for i in range(len(cluster_pids)):
                    for j in range(i + 1, len(cluster_pids)):
                        pair_counts[(cluster_pids[i], cluster_pids[j])] += 1

    # Strategy C: Bundle offers in accepted negotiations
    accepted_offers = (
        db.query(Offer)
        .filter(Offer.status.in_(["ACCEPTED", "ACCEPT"]))
        .all()
    )
    for off in accepted_offers:
        if hasattr(off, "offer_payload") and off.offer_payload and isinstance(off.offer_payload, dict):
            products_list = off.offer_payload.get("products", [])
            if len(products_list) >= 2:
                b_pids = sorted(list(set(p.get("id") for p in products_list if p.get("id") in product_map)))
                for i in range(len(b_pids)):
                    for j in range(i + 1, len(b_pids)):
                        pair_counts[(b_pids[i], b_pids[j])] += 1

    # Strategy D: Phase 11 multi-item OrderItems
    from app.models.order_item import OrderItem
    order_ids = [o.id for o in completed_orders]
    if order_ids:
        order_items = db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).all()
        items_by_order = defaultdict(set)
        for item in order_items:
            if item.product_id in product_map:
                items_by_order[item.order_id].add(item.product_id)
        for ord_id, p_ids in items_by_order.items():
            if len(p_ids) >= 2:
                p_list = sorted(list(p_ids))
                for i in range(len(p_list)):
                    for j in range(i + 1, len(p_list)):
                        pair_counts[(p_list[i], p_list[j])] += 1

    opportunities = []

    # 7. Evaluate and Score Qualified Product Pairs
    for (p1_id, p2_id), times_together in pair_counts.items():
        if times_together < min_co_purchases:
            continue

        prod_a = product_map.get(p1_id)
        prod_b = product_map.get(p2_id)
        if not prod_a or not prod_b:
            continue

        # Evaluate deterministic bundle pricing
        bundle_res = evaluate_bundle(prod_a, prod_b, policy)
        if bundle_res.get("status") != "ACCEPT":
            # If bundle engine rejected (e.g. max order value exceeded or bundle disabled)
            continue

        original_total = Decimal(str(bundle_res["original_total"]))
        suggested_bundle_price = Decimal(str(bundle_res["bundle_price"]))
        discount_percent = Decimal(str(bundle_res["discount_percent"]))
        savings = Decimal(str(bundle_res["savings"]))
        margin_percent = Decimal(str(bundle_res["margin_percent"]))

        # Inventory availability
        inv_a = inventory_map.get(prod_a.id)
        inv_b = inventory_map.get(prod_b.id)
        avail_a = max(0, (inv_a.quantity - inv_a.reserved_quantity) if inv_a else 0)
        avail_b = max(0, (inv_b.quantity - inv_b.reserved_quantity) if inv_b else 0)

        # Negotiation activity
        negs_a = len(negs_by_product[prod_a.id])
        negs_b = len(negs_by_product[prod_b.id])

        # Stock status & recommendation classification
        if avail_a <= 0 or avail_b <= 0:
            status = "DEFERRED_OUT_OF_STOCK"
            out_prod_name = prod_a.name if avail_a <= 0 else prod_b.name
            reason = f"High co-purchase pattern ({times_together} times), but {out_prod_name} is currently out of stock."
        elif avail_a <= 5 or avail_b <= 5:
            status = "DEFERRED_LOW_INVENTORY"
            reason = f"Frequently purchased together ({times_together} times). Low stock on hand; restock recommended before active promotion."
        elif negs_a >= 5 and negs_b >= 5:
            status = "STRONG_BUNDLE_OPPORTUNITY"
            reason = f"Strong co-purchase pattern ({times_together} times) combined with high negotiation demand across both products."
        else:
            status = "RECOMMENDED"
            reason = f"Frequently purchased together ({times_together} times) with healthy stock margins."

        # Opportunity Score calculation (bounded 0.00 to 100.00)
        orders_a_count = len(orders_by_product[prod_a.id])
        orders_b_count = len(orders_by_product[prod_b.id])
        min_orders = max(1, min(orders_a_count, orders_b_count))

        co_purchase_rate = min(Decimal("1.00"), Decimal(str(times_together)) / Decimal(str(min_orders)))
        co_purchase_subscore = co_purchase_rate * Decimal("50.00")
        volume_subscore = min(Decimal("30.00"), (Decimal(str(times_together)) / Decimal("10.00")) * Decimal("30.00"))
        negotiation_subscore = (
            Decimal("10.00") if (negs_a >= 5 or negs_b >= 5)
            else (Decimal("5.00") if (negs_a > 0 or negs_b > 0) else Decimal("0.00"))
        )
        inventory_subscore = (
            Decimal("10.00") if (avail_a > 10 and avail_b > 10)
            else (Decimal("5.00") if (avail_a > 0 and avail_b > 0) else Decimal("0.00"))
        )

        raw_score = co_purchase_subscore + volume_subscore + negotiation_subscore + inventory_subscore
        opportunity_score = min(Decimal("100.00"), max(Decimal("0.00"), raw_score)).quantize(Decimal("0.01"))

        opportunities.append({
            "product_a": {
                "id": prod_a.id,
                "name": prod_a.name,
                "price": Decimal(str(prod_a.price)).quantize(Decimal("0.01")),
                "cost_price": Decimal(str(prod_a.cost_price)).quantize(Decimal("0.01")),
            },
            "product_b": {
                "id": prod_b.id,
                "name": prod_b.name,
                "price": Decimal(str(prod_b.price)).quantize(Decimal("0.01")),
                "cost_price": Decimal(str(prod_b.cost_price)).quantize(Decimal("0.01")),
            },
            "times_bought_together": times_together,
            "original_total": original_total,
            "suggested_bundle_price": suggested_bundle_price,
            "discount_percent": discount_percent,
            "savings": savings,
            "margin_percent": margin_percent,
            "opportunity_score": opportunity_score,
            "status": status,
            "reason": reason,
        })

    # Sort opportunities: Highest opportunity score first
    opportunities.sort(key=lambda x: x["opportunity_score"], reverse=True)

    return {
        "merchant_id": merchant_id,
        "min_co_purchases": min_co_purchases,
        "total_opportunities": len(opportunities),
        "opportunities": opportunities,
    }
