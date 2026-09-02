from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.product import Product
from app.models.negotiation import Negotiation
from app.models.offer import Offer


def get_merchant_overview(db: Session, merchant_id: str) -> dict:
    """
    Deterministic calculation of high-level merchant metrics strictly from DB records.
    Correctly accounts for direct orders and allocated bundle items without double-counting.
    """
    # 1. Non-bundle direct orders
    direct_orders = (
        db.query(Order)
        .filter(
            Order.merchant_id == merchant_id,
            Order.order_type != "BUNDLE"
        )
        .all()
    )

    # 2. Bundle order items for this merchant
    from app.models.order_item import OrderItem
    bundle_items = (
        db.query(OrderItem)
        .filter(OrderItem.merchant_id == merchant_id)
        .all()
    )

    completed_direct = [
        o for o in direct_orders
        if o.status == "COMPLETED" or o.payment_status == "PAID"
    ]
    pending_direct = [
        o for o in direct_orders
        if o.status == "PENDING_PAYMENT" and o.payment_status != "PAID"
    ]
    failed_direct = [
        o for o in direct_orders
        if o.status == "FAILED" or o.payment_status == "FAILED"
    ]

    completed_bundle_items = [
        bi for bi in bundle_items
        if bi.order and (bi.order.status == "COMPLETED" or bi.order.payment_status == "PAID")
    ]
    pending_bundle_items = [
        bi for bi in bundle_items
        if bi.order and (bi.order.status == "PENDING_PAYMENT" and bi.order.payment_status != "PAID")
    ]
    failed_bundle_items = [
        bi for bi in bundle_items
        if bi.order and (bi.order.status == "FAILED" or bi.order.payment_status == "FAILED")
    ]

    completed_bundle_orders_count = len({bi.order_id for bi in completed_bundle_items})
    pending_bundle_orders_count = len({bi.order_id for bi in pending_bundle_items})
    failed_bundle_orders_count = len({bi.order_id for bi in failed_bundle_items})

    total_orders = len(direct_orders) + completed_bundle_orders_count + pending_bundle_orders_count + failed_bundle_orders_count
    completed_count = len(completed_direct) + completed_bundle_orders_count
    pending_count = len(pending_direct) + pending_bundle_orders_count
    failed_count = len(failed_direct) + failed_bundle_orders_count

    # 2. Revenue & Profit from completed orders only (proportional allocation for bundles)
    direct_rev = sum(
        (Decimal(str(o.total_amount)) for o in completed_direct),
        Decimal("0.00")
    )
    bundle_rev = sum(
        (Decimal(str(bi.allocated_amount)) for bi in completed_bundle_items),
        Decimal("0.00")
    )
    total_revenue = (direct_rev + bundle_rev).quantize(Decimal("0.01"))

    # Map product cost prices for quick lookup
    merchant_products = (
        db.query(Product)
        .filter(Product.merchant_id == merchant_id)
        .all()
    )
    product_cost_map = {
        p.id: Decimal(str(p.cost_price))
        for p in merchant_products
    }

    total_profit = Decimal("0.00")
    for o in completed_direct:
        cost = product_cost_map.get(o.product_id)
        if cost is None:
            prod = db.query(Product).filter(Product.id == o.product_id).first()
            cost = Decimal(str(prod.cost_price)) if prod else Decimal("0.00")
            product_cost_map[o.product_id] = cost
        
        profit = Decimal(str(o.total_amount)) - (cost * Decimal(o.quantity))
        total_profit += profit

    for bi in completed_bundle_items:
        cost = product_cost_map.get(bi.product_id)
        if cost is None:
            prod = db.query(Product).filter(Product.id == bi.product_id).first()
            cost = Decimal(str(prod.cost_price)) if prod else Decimal("0.00")
            product_cost_map[bi.product_id] = cost

        profit = Decimal(str(bi.allocated_amount)) - (cost * Decimal(bi.quantity))
        total_profit += profit

    total_profit = total_profit.quantize(Decimal("0.01"))

    # 3. Average Order Value
    if completed_count > 0:
        aov = (total_revenue / Decimal(completed_count)).quantize(Decimal("0.01"))
    else:
        aov = Decimal("0.00")

    # 4. Negotiation Volume & Outcomes
    all_negotiations = (
        db.query(Negotiation)
        .filter(Negotiation.merchant_id == merchant_id)
        .all()
    )
    total_negotiations = len(all_negotiations)
    accepted_negotiations = len([n for n in all_negotiations if n.status == "ACCEPTED"])
    countered_negotiations = len([n for n in all_negotiations if n.status in ("COUNTERED", "COUNTER")])
    rejected_negotiations = len([n for n in all_negotiations if n.status == "REJECTED"])
    cancelled_negotiations = len([n for n in all_negotiations if n.status == "CANCELLED"])

    if total_negotiations > 0:
        acceptance_rate = (
            (Decimal(accepted_negotiations) / Decimal(total_negotiations)) * Decimal("100")
        ).quantize(Decimal("0.01"))
    else:
        acceptance_rate = Decimal("0.00")

    # 5. Negotiation Discount & Revenue Metrics (from accepted offers & orders)
    accepted_neg_ids = [n.id for n in all_negotiations if n.status == "ACCEPTED"]
    accepted_offers = []
    if accepted_neg_ids:
        accepted_offers = (
            db.query(Offer)
            .filter(
                Offer.negotiation_id.in_(accepted_neg_ids),
                Offer.status == "ACCEPTED"
            )
            .all()
        )

    discounts = [
        Decimal(str(o.discount_percent))
        for o in accepted_offers
        if o.discount_percent is not None
    ]
    avg_discount = (
        (sum(discounts) / Decimal(len(discounts))).quantize(Decimal("0.01"))
        if discounts else Decimal("0.00")
    )

    prices = [
        Decimal(str(o.offered_price))
        for o in accepted_offers
        if o.offered_price is not None
    ]
    avg_negotiated_price = (
        (sum(prices) / Decimal(len(prices))).quantize(Decimal("0.01"))
        if prices else Decimal("0.00")
    )

    negotiated_completed_orders = [
        o for o in completed_direct
        if o.negotiation_id is not None
    ]
    negotiated_revenue = sum(
        (Decimal(str(o.total_amount)) for o in negotiated_completed_orders),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    return {
        "merchant_id": merchant_id,
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "completed_orders": completed_count,
        "pending_orders": pending_count,
        "failed_orders": failed_count,
        "total_profit": total_profit,
        "average_order_value": aov,
        "total_negotiations": total_negotiations,
        "accepted_negotiations": accepted_negotiations,
        "countered_negotiations": countered_negotiations,
        "rejected_negotiations": rejected_negotiations,
        "cancelled_negotiations": cancelled_negotiations,
        "negotiation_acceptance_rate": acceptance_rate,
        "average_discount_percent": avg_discount,
        "average_negotiated_price": avg_negotiated_price,
        "negotiated_revenue": negotiated_revenue,
    }


def get_product_performance(db: Session, merchant_id: str) -> list[dict]:
    """
    Returns merchant product performance metrics sorted by revenue descending.
    """
    products = (
        db.query(Product)
        .filter(Product.merchant_id == merchant_id)
        .all()
    )

    completed_direct = (
        db.query(Order)
        .filter(
            Order.merchant_id == merchant_id,
            Order.order_type != "BUNDLE",
            (Order.status == "COMPLETED") | (Order.payment_status == "PAID")
        )
        .all()
    )

    from app.models.order_item import OrderItem
    completed_bundle_items = (
        db.query(OrderItem)
        .filter(
            OrderItem.merchant_id == merchant_id,
            OrderItem.order.has(
                (Order.status == "COMPLETED") | (Order.payment_status == "PAID")
            )
        )
        .all()
    )

    performance_list = []
    for p in products:
        prod_orders = [o for o in completed_direct if o.product_id == p.id]
        prod_bundle_items = [bi for bi in completed_bundle_items if bi.product_id == p.id]

        units_sold = sum((o.quantity for o in prod_orders), 0) + sum((bi.quantity for bi in prod_bundle_items), 0)
        direct_revenue = sum(
            (Decimal(str(o.total_amount)) for o in prod_orders),
            Decimal("0.00")
        )
        bundle_revenue = sum(
            (Decimal(str(bi.allocated_amount)) for bi in prod_bundle_items),
            Decimal("0.00")
        )
        revenue = (direct_revenue + bundle_revenue).quantize(Decimal("0.01"))
        
        cost_price = Decimal(str(p.cost_price)).quantize(Decimal("0.01"))
        listed_price = Decimal(str(p.price)).quantize(Decimal("0.01"))
        profit = (revenue - (cost_price * Decimal(units_sold))).quantize(Decimal("0.01"))

        performance_list.append({
            "product_id": p.id,
            "product_name": p.name,
            "listed_price": listed_price,
            "cost_price": cost_price,
            "units_sold": units_sold,
            "revenue": revenue,
            "profit": profit,
            "order_count": len(prod_orders) + len(prod_bundle_items),
        })

    # Sort products by revenue descending
    performance_list.sort(key=lambda x: x["revenue"], reverse=True)
    return performance_list


def get_recent_orders(db: Session, merchant_id: str, limit: int = 20) -> list[dict]:
    """
    Returns recent merchant orders sorted newest first.
    Excludes any sensitive keys or signatures.
    """
    orders = (
        db.query(Order)
        .filter(Order.merchant_id == merchant_id)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .all()
    )

    product_ids = {o.product_id for o in orders}
    products = (
        db.query(Product)
        .filter(Product.id.in_(product_ids))
        .all()
    ) if product_ids else []
    product_name_map = {p.id: p.name for p in products}

    results = []
    for o in orders:
        results.append({
            "order_id": o.id,
            "product_id": o.product_id,
            "product_name": product_name_map.get(o.product_id, "Product"),
            "quantity": o.quantity,
            "unit_price": Decimal(str(o.unit_price)).quantize(Decimal("0.01")),
            "total_amount": Decimal(str(o.total_amount)).quantize(Decimal("0.01")),
            "order_status": o.status,
            "payment_status": o.payment_status,
            "created_at": o.created_at.isoformat() if o.created_at else None,
        })

    return results


def get_negotiation_analytics(db: Session, merchant_id: str) -> dict:
    """
    Deep-dive negotiation analytics and conversion funnel for Haggle merchant intelligence.
    """
    # 1. Merchant Products & Cost Map
    merchant_products = (
        db.query(Product)
        .filter(Product.merchant_id == merchant_id)
        .all()
    )
    product_cost_map = {
        p.id: Decimal(str(p.cost_price))
        for p in merchant_products
    }

    # 2. All Orders for Merchant
    all_orders = (
        db.query(Order)
        .filter(Order.merchant_id == merchant_id)
        .all()
    )
    completed_orders = [
        o for o in all_orders
        if o.status == "COMPLETED" or o.payment_status == "PAID"
    ]
    completed_negotiated_orders = [
        o for o in completed_orders
        if o.negotiation_id is not None
    ]
    completed_normal_orders = [
        o for o in completed_orders
        if o.negotiation_id is None
    ]

    total_revenue = sum(
        (Decimal(str(o.total_amount)) for o in completed_orders),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    # 3. All Negotiations for Merchant
    all_negotiations = (
        db.query(Negotiation)
        .filter(Negotiation.merchant_id == merchant_id)
        .all()
    )
    total_negotiations = len(all_negotiations)
    accepted_negotiations = len([n for n in all_negotiations if n.status == "ACCEPTED"])
    countered_negotiations = len([n for n in all_negotiations if n.status in ("COUNTERED", "COUNTER")])
    rejected_negotiations = len([n for n in all_negotiations if n.status == "REJECTED"])
    cancelled_negotiations = len([n for n in all_negotiations if n.status == "CANCELLED"])
    completed_neg_orders_count = len(completed_negotiated_orders)

    acceptance_rate = (
        (Decimal(accepted_negotiations) / Decimal(total_negotiations) * Decimal("100")).quantize(Decimal("0.01"))
        if total_negotiations > 0 else Decimal("0.00")
    )
    negotiation_to_order_rate = (
        (Decimal(completed_neg_orders_count) / Decimal(total_negotiations) * Decimal("100")).quantize(Decimal("0.01"))
        if total_negotiations > 0 else Decimal("0.00")
    )
    accepted_to_order_rate = (
        (Decimal(completed_neg_orders_count) / Decimal(accepted_negotiations) * Decimal("100")).quantize(Decimal("0.01"))
        if accepted_negotiations > 0 else Decimal("0.00")
    )

    funnel_metrics = {
        "total": total_negotiations,
        "countered": countered_negotiations,
        "accepted": accepted_negotiations,
        "rejected": rejected_negotiations,
        "cancelled": cancelled_negotiations,
        "completed_orders": completed_neg_orders_count,
        "acceptance_rate": acceptance_rate,
        "negotiation_to_order_rate": negotiation_to_order_rate,
        "accepted_to_order_rate": accepted_to_order_rate,
    }

    # 4. Negotiated Revenue & Profit
    negotiated_revenue = sum(
        (Decimal(str(o.total_amount)) for o in completed_negotiated_orders),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    negotiated_profit = sum(
        (
            Decimal(str(o.total_amount)) - (product_cost_map.get(o.product_id, Decimal("0.00")) * Decimal(o.quantity))
            for o in completed_negotiated_orders
        ),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    negotiated_units_sold = sum((o.quantity for o in completed_negotiated_orders), 0)
    haggle_revenue_share = (
        (negotiated_revenue / total_revenue * Decimal("100")).quantize(Decimal("0.01"))
        if total_revenue > 0 else Decimal("0.00")
    )
    haggle_order_share = (
        (Decimal(completed_neg_orders_count) / Decimal(len(completed_orders)) * Decimal("100")).quantize(Decimal("0.01"))
        if completed_orders else Decimal("0.00")
    )

    revenue_metrics = {
        "negotiated_revenue": negotiated_revenue,
        "negotiated_profit": negotiated_profit,
        "negotiated_orders": completed_neg_orders_count,
        "negotiated_units_sold": negotiated_units_sold,
        "haggle_revenue_share": haggle_revenue_share,
        "haggle_order_share": haggle_order_share,
    }

    # 5. Normal vs Negotiated Comparison
    normal_revenue = sum(
        (Decimal(str(o.total_amount)) for o in completed_normal_orders),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    normal_profit = sum(
        (
            Decimal(str(o.total_amount)) - (product_cost_map.get(o.product_id, Decimal("0.00")) * Decimal(o.quantity))
            for o in completed_normal_orders
        ),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    comparison_metrics = {
        "normal_orders": len(completed_normal_orders),
        "normal_revenue": normal_revenue,
        "normal_profit": normal_profit,
        "negotiated_orders": completed_neg_orders_count,
        "negotiated_revenue": negotiated_revenue,
        "negotiated_profit": negotiated_profit,
    }

    # 6. Accepted Offers & Discount Analytics
    merchant_neg_ids = [n.id for n in all_negotiations]
    accepted_neg_ids = [n.id for n in all_negotiations if n.status == "ACCEPTED"]
    accepted_offers = []
    if accepted_neg_ids:
        accepted_offers = (
            db.query(Offer)
            .filter(
                Offer.negotiation_id.in_(accepted_neg_ids),
                Offer.status == "ACCEPTED"
            )
            .all()
        )

    discounts_list = [
        Decimal(str(o.discount_percent))
        for o in accepted_offers
        if o.discount_percent is not None
    ]
    avg_discount = (
        (sum(discounts_list) / Decimal(len(discounts_list))).quantize(Decimal("0.01"))
        if discounts_list else Decimal("0.00")
    )
    min_discount = (
        min(discounts_list).quantize(Decimal("0.01"))
        if discounts_list else Decimal("0.00")
    )
    max_discount = (
        max(discounts_list).quantize(Decimal("0.01"))
        if discounts_list else Decimal("0.00")
    )
    total_discount_amount = sum(
        (
            max(Decimal("0.00"), Decimal(str(o.original_price)) - Decimal(str(o.offered_price)))
            for o in accepted_offers
        ),
        Decimal("0.00")
    ).quantize(Decimal("0.01"))

    discount_metrics = {
        "average_discount_percent": avg_discount,
        "minimum_discount_percent": min_discount,
        "maximum_discount_percent": max_discount,
        "total_discount_amount": total_discount_amount,
    }

    # 7. Offers Statistics
    all_offers = []
    if merchant_neg_ids:
        all_offers = (
            db.query(Offer)
            .filter(Offer.negotiation_id.in_(merchant_neg_ids))
            .all()
        )

    accepted_offers_count = len([o for o in all_offers if o.status == "ACCEPTED"])
    rejected_offers_count = len([o for o in all_offers if o.status == "REJECTED"])
    countered_offers_count = len([o for o in all_offers if o.status in ("COUNTERED", "COUNTER", "COUNTER_OFFER")])

    buyer_prices = [
        Decimal(str(o.buyer_price))
        for o in all_offers
        if o.buyer_price is not None
    ]
    avg_buyer_offer = (
        (sum(buyer_prices) / Decimal(len(buyer_prices))).quantize(Decimal("0.01"))
        if buyer_prices else Decimal("0.00")
    )

    accepted_prices = [
        Decimal(str(o.offered_price))
        for o in all_offers
        if o.status == "ACCEPTED" and o.offered_price is not None
    ]
    avg_accepted_price = (
        (sum(accepted_prices) / Decimal(len(accepted_prices))).quantize(Decimal("0.01"))
        if accepted_prices else Decimal("0.00")
    )

    counter_prices = [
        Decimal(str(o.offered_price))
        for o in all_offers
        if o.status in ("COUNTERED", "COUNTER", "COUNTER_OFFER") and o.offered_price is not None
    ]
    avg_counter_price = (
        (sum(counter_prices) / Decimal(len(counter_prices))).quantize(Decimal("0.01"))
        if counter_prices else Decimal("0.00")
    )

    offers_metrics = {
        "accepted_offers": accepted_offers_count,
        "rejected_offers": rejected_offers_count,
        "countered_offers": countered_offers_count,
        "average_buyer_offer": avg_buyer_offer,
        "average_accepted_price": avg_accepted_price,
        "average_counter_price": avg_counter_price,
    }

    # 8. Product-Level Negotiation Metrics
    product_analytics_list = []
    for p in merchant_products:
        p_negs = [n for n in all_negotiations if n.product_id == p.id]
        p_negs_count = len(p_negs)
        p_acc = len([n for n in p_negs if n.status == "ACCEPTED"])
        p_rej = len([n for n in p_negs if n.status == "REJECTED"])
        p_acc_rate = (
            (Decimal(p_acc) / Decimal(p_negs_count) * Decimal("100")).quantize(Decimal("0.01"))
            if p_negs_count > 0 else Decimal("0.00")
        )

        p_orders = [o for o in completed_negotiated_orders if o.product_id == p.id]
        p_neg_revenue = sum(
            (Decimal(str(o.total_amount)) for o in p_orders),
            Decimal("0.00")
        ).quantize(Decimal("0.01"))
        p_neg_units = sum((o.quantity for o in p_orders), 0)
        p_neg_profit = (
            p_neg_revenue - (Decimal(str(p.cost_price)) * Decimal(p_neg_units))
        ).quantize(Decimal("0.01"))

        p_acc_offers = [
            o for o in accepted_offers
            if o.negotiation_id in {n.id for n in p_negs if n.status == "ACCEPTED"}
        ]
        p_discounts = [
            Decimal(str(o.discount_percent))
            for o in p_acc_offers
            if o.discount_percent is not None
        ]
        p_avg_discount = (
            (sum(p_discounts) / Decimal(len(p_discounts))).quantize(Decimal("0.01"))
            if p_discounts else Decimal("0.00")
        )
        p_prices = [
            Decimal(str(o.offered_price))
            for o in p_acc_offers
            if o.offered_price is not None
        ]
        p_avg_price = (
            (sum(p_prices) / Decimal(len(p_prices))).quantize(Decimal("0.01"))
            if p_prices else Decimal("0.00")
        )

        # Deterministic Insight Label
        if p_negs_count == 0:
            insight_label = "No Negotiations"
        elif p_acc_rate >= Decimal("60.00"):
            insight_label = "High Conversion"
        elif p_negs_count >= 10:
            insight_label = "High Negotiation Demand"
        elif p_negs_count >= 3 and p_acc_rate < Decimal("40.00"):
            insight_label = "Low Acceptance"
        elif p_avg_discount >= Decimal("15.00"):
            insight_label = "High Discount"
        else:
            insight_label = "Steady"

        product_analytics_list.append({
            "product_id": p.id,
            "product_name": p.name,
            "negotiations": p_negs_count,
            "accepted_negotiations": p_acc,
            "rejected_negotiations": p_rej,
            "acceptance_rate": p_acc_rate,
            "negotiated_orders": len(p_orders),
            "negotiated_revenue": p_neg_revenue,
            "negotiated_profit": p_neg_profit,
            "average_discount_percent": p_avg_discount,
            "average_accepted_price": p_avg_price,
            "insight_label": insight_label,
        })

    # Sort by negotiated revenue descending
    product_analytics_list.sort(key=lambda x: x["negotiated_revenue"], reverse=True)

    return {
        "merchant_id": merchant_id,
        "funnel": funnel_metrics,
        "revenue": revenue_metrics,
        "discounts": discount_metrics,
        "comparison": comparison_metrics,
        "offers": offers_metrics,
        "products": product_analytics_list,
    }
