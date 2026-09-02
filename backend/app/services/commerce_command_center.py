"""
Phase: Commerce Command Center Aggregation Service
==================================================

Provides authoritative, deterministic aggregation of metrics across all merchants
belonging to a specific Commerce.

Key Guarantees:
- Strict Commerce isolation: Only merchants with matching commerce_id are included.
- Anti-Double-Counting: Bundle orders are counted exactly once at the commerce level.
- Multi-merchant profit and inventory allocations computed authoritatively.
- Safe zero-handling for empty commerces (never raises 500, NaN, or ZeroDivisionError).
"""

from decimal import Decimal
from typing import List, Dict, Any, Optional
from collections import defaultdict
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.negotiation import Negotiation
from app.models.bundle import Bundle, BundleItem
from app.models.growth_action import GrowthAction
from app.services.growth_action_engine import generate_merchant_growth_actions
from app.services.bundle_opportunity_engine import get_bundle_opportunities


def _get_field(obj, field, default=None):
    if hasattr(obj, field):
        return getattr(obj, field)
    if isinstance(obj, dict):
        return obj.get(field, default)
    return default


def get_commerce_merchants(db: Session, commerce_id: str) -> List[Merchant]:
    """Returns all merchants belonging to the given commerce."""
    return db.query(Merchant).filter(Merchant.commerce_id == commerce_id).all()


def get_commerce_command_center_overview(db: Session, commerce_id: str) -> dict:
    """
    Deterministically computes comprehensive commerce overview metrics across all its merchants.
    """
    commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
    commerce_name = commerce.name if commerce else "Commerce Command Center"

    merchants = get_commerce_merchants(db, commerce_id)
    merchant_ids = [m.id for m in merchants]
    currency = merchants[0].currency if merchants and merchants[0].currency else "INR"

    # -----------------------------------------------------------------
    # 1. PRODUCTS & INVENTORY MAP
    # -----------------------------------------------------------------
    products = db.query(Product).filter(Product.merchant_id.in_(merchant_ids)).all() if merchant_ids else []
    product_pids = [p.id for p in products]
    product_cost_map = {p.id: Decimal(str(p.cost_price or 0)) for p in products}

    inventories = db.query(Inventory).filter(Inventory.product_id.in_(product_pids)).all() if product_pids else []
    inv_map = {}
    total_physical = 0
    total_reserved = 0
    total_available = 0
    low_stock_count = 0
    out_of_stock_count = 0
    overstocked_count = 0

    for inv in inventories:
        q = inv.quantity or 0
        r = inv.reserved_quantity or 0
        avail = max(0, q - r)
        inv_map[inv.product_id] = avail

        total_physical += q
        total_reserved += r
        total_available += avail

        if avail <= 0:
            out_of_stock_count += 1
        elif avail <= 5:
            low_stock_count += 1
        elif avail >= 50:
            overstocked_count += 1

    # -----------------------------------------------------------------
    # 2. ORDERS, REVENUE & PROFIT (Strict Anti-Double-Counting)
    # -----------------------------------------------------------------
    direct_orders = (
        db.query(Order)
        .filter(Order.merchant_id.in_(merchant_ids), Order.order_type != "BUNDLE")
        .all()
    ) if merchant_ids else []

    # Identify commerce-level bundle orders
    commerce_bundles = (
        db.query(Bundle)
        .filter(
            or_(
                Bundle.commerce_id == commerce_id,
                Bundle.merchant_id.in_(merchant_ids)
            )
        )
        .all()
    ) if merchant_ids else []
    commerce_bundle_ids = {b.id for b in commerce_bundles}

    # Find bundle orders for this commerce
    bundle_orders_query = db.query(Order).filter(
        or_(
            Order.order_type == "BUNDLE",
            Order.bundle_id.in_(commerce_bundle_ids) if commerce_bundle_ids else False
        )
    )
    bundle_orders_all = bundle_orders_query.all()
    
    # Filter bundle orders that belong to this commerce
    relevant_bundle_orders = []
    for bo in bundle_orders_all:
        if bo.bundle_id and bo.bundle_id in commerce_bundle_ids:
            relevant_bundle_orders.append(bo)
        elif bo.items and any(it.merchant_id in merchant_ids for it in bo.items):
            relevant_bundle_orders.append(bo)

    completed_direct = [o for o in direct_orders if o.status == "COMPLETED" or o.payment_status == "PAID"]
    pending_direct = [o for o in direct_orders if o.status == "PENDING_PAYMENT" and o.payment_status != "PAID"]
    failed_direct = [o for o in direct_orders if o.status == "FAILED" or o.payment_status == "FAILED"]

    completed_bundles = [o for o in relevant_bundle_orders if o.status == "COMPLETED" or o.payment_status == "PAID"]
    pending_bundles = [o for o in relevant_bundle_orders if o.status == "PENDING_PAYMENT" and o.payment_status != "PAID"]
    failed_bundles = [o for o in relevant_bundle_orders if o.status == "FAILED" or o.payment_status == "FAILED"]

    # Revenue: Direct Order Revenue + Unique Bundle Order Revenue
    direct_revenue = sum((Decimal(str(o.total_amount)) for o in completed_direct), Decimal("0.00"))
    bundle_revenue = sum((Decimal(str(o.total_amount)) for o in completed_bundles), Decimal("0.00"))
    total_revenue = (direct_revenue + bundle_revenue).quantize(Decimal("0.01"))

    completed_orders_count = len(completed_direct) + len(completed_bundles)
    pending_orders_count = len(pending_direct) + len(pending_bundles)
    failed_orders_count = len(failed_direct) + len(failed_bundles)
    total_orders_count = completed_orders_count + pending_orders_count + failed_orders_count

    # Profit calculation
    total_profit = Decimal("0.00")
    # Direct orders profit
    for o in completed_direct:
        cost = product_cost_map.get(o.product_id, Decimal("0.00"))
        profit = Decimal(str(o.total_amount)) - (cost * Decimal(o.quantity))
        total_profit += profit

    # Bundle orders profit (summing allocated amounts for commerce merchants minus costs)
    for bo in completed_bundles:
        if bo.items:
            for it in bo.items:
                if it.merchant_id in merchant_ids:
                    c = product_cost_map.get(it.product_id, Decimal("0.00"))
                    p = Decimal(str(it.allocated_amount)) - (c * Decimal(it.quantity))
                    total_profit += p
        else:
            total_profit += Decimal(str(bo.total_amount)) * Decimal("0.20")  # Default conservative margin

    total_profit = total_profit.quantize(Decimal("0.01"))

    aov = (total_revenue / completed_orders_count).quantize(Decimal("0.01")) if completed_orders_count > 0 else Decimal("0.00")

    # -----------------------------------------------------------------
    # 3. NEGOTIATION METRICS
    # -----------------------------------------------------------------
    negs = db.query(Negotiation).filter(Negotiation.merchant_id.in_(merchant_ids)).all() if merchant_ids else []
    total_sessions = len(negs)
    accepted_sessions = sum(1 for n in negs if n.status == "ACCEPTED")

    completed_negotiated_orders = [o for o in completed_direct if o.negotiation_id is not None]
    negotiated_revenue = sum((Decimal(str(o.total_amount)) for o in completed_negotiated_orders), Decimal("0.00"))

    negotiated_profit = Decimal("0.00")
    for o in completed_negotiated_orders:
        cost = product_cost_map.get(o.product_id, Decimal("0.00"))
        negotiated_profit += (Decimal(str(o.total_amount)) - (cost * Decimal(o.quantity)))
    negotiated_profit = negotiated_profit.quantize(Decimal("0.01"))

    acceptance_rate = ((Decimal(accepted_sessions) / Decimal(total_sessions)) * Decimal("100.0")).quantize(Decimal("0.01")) if total_sessions > 0 else Decimal("0.00")
    neg_to_sale_rate = ((Decimal(len(completed_negotiated_orders)) / Decimal(total_sessions)) * Decimal("100.0")).quantize(Decimal("0.01")) if total_sessions > 0 else Decimal("0.00")
    haggle_share = ((negotiated_revenue / total_revenue) * Decimal("100.0")).quantize(Decimal("0.01")) if total_revenue > 0 else Decimal("0.00")

    # -----------------------------------------------------------------
    # 4. GROWTH ACTIONS & BUNDLE OPPORTUNITIES
    # -----------------------------------------------------------------
    growth_actions = []
    bundle_opps = []
    if merchant_ids:
        for m in merchants:
            m_actions = generate_merchant_growth_actions(db=db, merchant_id=m.id)
            growth_actions.extend(m_actions)
            m_opps = get_bundle_opportunities(db=db, merchant_id=m.id).get("opportunities", [])
            bundle_opps.extend(m_opps)

    active_actions = [a for a in growth_actions if _get_field(a, "status") in ["NEW", "REVIEWED", "ACCEPTED"]]
    completed_actions = [a for a in growth_actions if _get_field(a, "status") == "COMPLETED"]

    high_pri_count = sum(1 for a in active_actions if _get_field(a, "priority") == "HIGH")
    bundle_act_count = sum(1 for a in active_actions if _get_field(a, "type") == "BUNDLE_RECOMMENDATION")
    margin_act_count = sum(1 for a in active_actions if _get_field(a, "type") == "MARGIN_OPTIMIZATION")
    restock_act_count = sum(1 for a in active_actions if _get_field(a, "type") == "RESTOCK_RECOMMENDATION")
    growth_act_count = sum(1 for a in active_actions if _get_field(a, "type") == "PRODUCT_GROWTH")
    neg_act_count = sum(1 for a in active_actions if _get_field(a, "type") == "NEGOTIATION")

    active_bundles_count = sum(1 for b in commerce_bundles if b.active)
    cross_merchant_bundles_count = sum(
        1 for b in commerce_bundles if b.active and (b.bundle_type == "CROSS_MERCHANT" or len({it.product.merchant_id for it in b.items if it.product}) > 1)
    )

    return {
        "commerce_id": commerce_id,
        "commerce_name": commerce_name,
        "merchant_count": len(merchants),
        "product_count": len(products),
        "currency": currency,
        "revenue": {
            "total_revenue": total_revenue,
            "total_orders": total_orders_count,
            "completed_orders": completed_orders_count,
            "pending_orders": pending_orders_count,
            "total_profit": total_profit,
            "average_order_value": aov,
        },
        "inventory": {
            "products_monitored": len(products),
            "total_units_in_stock": total_physical,
            "reserved_units": total_reserved,
            "available_units": total_available,
            "low_stock_count": low_stock_count,
            "out_of_stock_count": out_of_stock_count,
            "overstocked_count": overstocked_count,
        },
        "negotiation": {
            "total_sessions": total_sessions,
            "accepted_sessions": accepted_sessions,
            "completed_negotiated_orders": len(completed_negotiated_orders),
            "negotiated_revenue": negotiated_revenue,
            "negotiated_profit": negotiated_profit,
            "haggle_revenue_share": haggle_share,
            "negotiation_to_sale_rate": neg_to_sale_rate,
            "negotiation_acceptance_rate": acceptance_rate,
        },
        "growth_actions": {
            "active": len(active_actions),
            "high_priority": high_pri_count,
            "bundle": bundle_act_count,
            "margin": margin_act_count,
            "restock": restock_act_count,
            "product_growth": growth_act_count,
            "negotiation": neg_act_count,
            "completed": len(completed_actions),
        },
        "bundles": {
            "active_bundles": active_bundles_count,
            "cross_merchant_bundles": cross_merchant_bundles_count,
            "bundle_opportunities": len(bundle_opps),
        }
    }


def get_commerce_inventory_analytics(db: Session, commerce_id: str) -> dict:
    """
    Returns aggregated inventory analytics and per-merchant breakdown for a commerce.
    """
    merchants = get_commerce_merchants(db, commerce_id)
    merchant_ids = [m.id for m in merchants]

    products = db.query(Product).filter(Product.merchant_id.in_(merchant_ids)).all() if merchant_ids else []
    pids = [p.id for p in products]
    inventories = db.query(Inventory).filter(Inventory.product_id.in_(pids)).all() if pids else []
    inv_map = {inv.product_id: inv for inv in inventories}

    total_physical = 0
    total_reserved = 0
    total_available = 0
    low_stock_count = 0
    out_of_stock_count = 0
    overstocked_count = 0

    merchant_breakdown_dict = defaultdict(lambda: {"products": 0, "available_units": 0, "low_stock": 0, "out_of_stock": 0})
    product_reports = []

    for p in products:
        inv = inv_map.get(p.id)
        q = inv.quantity if inv else 0
        r = inv.reserved_quantity if inv else 0
        avail = max(0, q - r)

        total_physical += q
        total_reserved += r
        total_available += avail

        m_data = merchant_breakdown_dict[p.merchant_id]
        m_data["products"] += 1
        m_data["available_units"] += avail

        status = "HEALTHY"
        if avail <= 0:
            out_of_stock_count += 1
            m_data["out_of_stock"] += 1
            status = "OUT_OF_STOCK"
        elif avail <= 5:
            low_stock_count += 1
            m_data["low_stock"] += 1
            status = "LOW_STOCK"
        elif avail >= 50:
            overstocked_count += 1
            status = "OVERSTOCKED"

        product_reports.append({
            "product_id": p.id,
            "product_name": p.name,
            "merchant_id": p.merchant_id,
            "category": p.category,
            "price": str(p.price),
            "stock": {
                "quantity": q,
                "reserved": r,
                "available": avail,
            },
            "status": status,
        })

    merchant_breakdown = []
    for m in merchants:
        m_stat = merchant_breakdown_dict[m.id]
        merchant_breakdown.append({
            "merchant_id": m.id,
            "merchant_name": m.name,
            "products": m_stat["products"],
            "available_units": m_stat["available_units"],
            "low_stock": m_stat["low_stock"],
            "out_of_stock": m_stat["out_of_stock"],
        })

    return {
        "commerce_id": commerce_id,
        "products_monitored": len(products),
        "total_units_in_stock": total_physical,
        "reserved_units": total_reserved,
        "available_units": total_available,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "overstocked_count": overstocked_count,
        "merchants": merchant_breakdown,
        "products": product_reports,
    }


def get_commerce_negotiation_analytics(db: Session, commerce_id: str) -> dict:
    """
    Returns aggregated negotiation analytics across all merchants in a commerce.
    """
    merchants = get_commerce_merchants(db, commerce_id)
    merchant_ids = [m.id for m in merchants]

    negs = db.query(Negotiation).filter(Negotiation.merchant_id.in_(merchant_ids)).all() if merchant_ids else []
    total_sessions = len(negs)
    accepted_sessions = sum(1 for n in negs if n.status == "ACCEPTED")

    # Get completed direct orders
    completed_direct = (
        db.query(Order)
        .filter(
            Order.merchant_id.in_(merchant_ids),
            Order.order_type != "BUNDLE",
            or_(Order.status == "COMPLETED", Order.payment_status == "PAID")
        )
        .all()
    ) if merchant_ids else []

    completed_neg_orders = [o for o in completed_direct if o.negotiation_id is not None]
    neg_rev = sum((Decimal(str(o.total_amount)) for o in completed_neg_orders), Decimal("0.00"))

    # Product costs
    products = db.query(Product).filter(Product.merchant_id.in_(merchant_ids)).all() if merchant_ids else []
    cost_map = {p.id: Decimal(str(p.cost_price or 0)) for p in products}

    neg_profit = Decimal("0.00")
    for o in completed_neg_orders:
        c = cost_map.get(o.product_id, Decimal("0.00"))
        neg_profit += (Decimal(str(o.total_amount)) - (c * Decimal(o.quantity)))
    neg_profit = neg_profit.quantize(Decimal("0.01"))

    # Total commerce revenue for share
    overview = get_commerce_command_center_overview(db, commerce_id)
    total_rev = overview["revenue"]["total_revenue"]

    acc_rate = ((Decimal(accepted_sessions) / Decimal(total_sessions)) * Decimal("100.0")).quantize(Decimal("0.01")) if total_sessions > 0 else Decimal("0.00")
    sale_rate = ((Decimal(len(completed_neg_orders)) / Decimal(total_sessions)) * Decimal("100.0")).quantize(Decimal("0.01")) if total_sessions > 0 else Decimal("0.00")
    share = ((neg_rev / total_rev) * Decimal("100.0")).quantize(Decimal("0.01")) if total_rev > 0 else Decimal("0.00")

    # Merchant breakdown
    merchant_breakdown = []
    for m in merchants:
        m_negs = [n for n in negs if n.merchant_id == m.id]
        m_acc = sum(1 for n in m_negs if n.status == "ACCEPTED")
        m_completed = [o for o in completed_neg_orders if o.merchant_id == m.id]
        m_rev = sum((Decimal(str(o.total_amount)) for o in m_completed), Decimal("0.00"))
        merchant_breakdown.append({
            "merchant_id": m.id,
            "merchant_name": m.name,
            "total_sessions": len(m_negs),
            "accepted_sessions": m_acc,
            "completed_sales": len(m_completed),
            "negotiated_revenue": str(m_rev),
        })

    return {
        "commerce_id": commerce_id,
        "total_sessions": total_sessions,
        "accepted_sessions": accepted_sessions,
        "completed_negotiated_orders": len(completed_neg_orders),
        "negotiated_revenue": neg_rev,
        "negotiated_profit": neg_profit,
        "haggle_revenue_share": share,
        "negotiation_to_sale_rate": sale_rate,
        "negotiation_acceptance_rate": acc_rate,
        "merchant_breakdown": merchant_breakdown,
    }


def get_commerce_merchant_performance(db: Session, commerce_id: str) -> List[dict]:
    """
    Returns breakdown of financial and operational performance per merchant within the commerce.
    Sorted by revenue descending.
    """
    merchants = get_commerce_merchants(db, commerce_id)
    if not merchants:
        return []

    merchant_ids = [m.id for m in merchants]

    # Map product counts & inventories
    products = db.query(Product).filter(Product.merchant_id.in_(merchant_ids)).all()
    p_by_m = defaultdict(list)
    for p in products:
        p_by_m[p.merchant_id].append(p)

    inventories = db.query(Inventory).filter(Inventory.product_id.in_([p.id for p in products])).all() if products else []
    inv_avail_by_p = {inv.product_id: max(0, (inv.quantity or 0) - (inv.reserved_quantity or 0)) for inv in inventories}

    # Orders per merchant
    direct_orders = (
        db.query(Order)
        .filter(
            Order.merchant_id.in_(merchant_ids),
            Order.order_type != "BUNDLE",
            or_(Order.status == "COMPLETED", Order.payment_status == "PAID")
        )
        .all()
    )
    direct_by_m = defaultdict(list)
    for o in direct_orders:
        direct_by_m[o.merchant_id].append(o)

    # Bundle order items
    bundle_items = (
        db.query(OrderItem)
        .filter(OrderItem.merchant_id.in_(merchant_ids))
        .all()
    )
    bundle_items_by_m = defaultdict(list)
    for bi in bundle_items:
        if bi.order and (bi.order.status == "COMPLETED" or bi.order.payment_status == "PAID"):
            bundle_items_by_m[bi.merchant_id].append(bi)

    # Negotiations per merchant
    negs = db.query(Negotiation).filter(Negotiation.merchant_id.in_(merchant_ids)).all()
    negs_by_m = defaultdict(int)
    for n in negs:
        negs_by_m[n.merchant_id] += 1

    performance = []
    for m in merchants:
        m_prods = p_by_m[m.id]
        m_inv = sum(inv_avail_by_p.get(p.id, 0) for p in m_prods)

        m_direct = direct_by_m[m.id]
        m_bundle_it = bundle_items_by_m[m.id]

        m_direct_rev = sum((Decimal(str(o.total_amount)) for o in m_direct), Decimal("0.00"))
        m_bundle_rev = sum((Decimal(str(bi.allocated_amount)) for bi in m_bundle_it), Decimal("0.00"))
        m_total_rev = (m_direct_rev + m_bundle_rev).quantize(Decimal("0.01"))

        cost_map = {p.id: Decimal(str(p.cost_price or 0)) for p in m_prods}
        m_profit = Decimal("0.00")
        for o in m_direct:
            c = cost_map.get(o.product_id, Decimal("0.00"))
            m_profit += (Decimal(str(o.total_amount)) - (c * Decimal(o.quantity)))
        for bi in m_bundle_it:
            c = cost_map.get(bi.product_id, Decimal("0.00"))
            m_profit += (Decimal(str(bi.allocated_amount)) - (c * Decimal(bi.quantity)))

        m_profit = m_profit.quantize(Decimal("0.01"))

        m_orders_count = len(m_direct) + len({bi.order_id for bi in m_bundle_it})
        m_growth_actions = generate_merchant_growth_actions(db=db, merchant_id=m.id)
        active_actions_count = sum(1 for a in m_growth_actions if _get_field(a, "status") in ["NEW", "REVIEWED", "ACCEPTED"])

        performance.append({
            "merchant_id": m.id,
            "merchant_name": m.name,
            "revenue": m_total_rev,
            "orders": m_orders_count,
            "profit": m_profit,
            "products": len(m_prods),
            "available_inventory": m_inv,
            "negotiation_sessions": negs_by_m[m.id],
            "growth_actions": active_actions_count,
        })

    # Sort descending by revenue, tie break by merchant_name asc
    performance.sort(key=lambda x: (-x["revenue"], x["merchant_name"]))
    return performance
