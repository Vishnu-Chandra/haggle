from decimal import Decimal
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.negotiation import Negotiation

# Centralized Deterministic Thresholds
STOCK_OUT_OF_STOCK_THRESHOLD = 0
STOCK_CRITICAL_THRESHOLD = 5
STOCK_LOW_THRESHOLD = 10
DAYS_OF_STOCK_HIGH_PRIORITY_THRESHOLD = Decimal("7.00")
DAYS_OF_STOCK_MEDIUM_PRIORITY_THRESHOLD = Decimal("14.00")
DAYS_OF_STOCK_OVERSTOCKED_THRESHOLD = Decimal("60.00")
HIGH_DEMAND_NEGOTIATION_COUNT_THRESHOLD = 5
DEFAULT_ANALYSIS_PERIOD_DAYS = 30


def get_merchant_inventory_analytics(
    db: Session,
    merchant_id: str,
    analysis_period_days: int = DEFAULT_ANALYSIS_PERIOD_DAYS
) -> dict:
    """
    Deterministic inventory intelligence and restock analytics.
    Calculates real-time availability, sales velocity, days/weeks of stock cover,
    restock urgency, and demand-inventory alignment.
    """
    # 1. Fetch all products belonging to this merchant (strict isolation)
    products = (
        db.query(Product)
        .filter(Product.merchant_id == merchant_id)
        .all()
    )

    product_ids = [p.id for p in products]

    # 2. Fetch inventory records for merchant products
    inventories = []
    if product_ids:
        inventories = (
            db.query(Inventory)
            .filter(Inventory.product_id.in_(product_ids))
            .all()
        )
    inventory_map = {inv.product_id: inv for inv in inventories}

    # 3. Fetch completed/paid orders for this merchant
    completed_orders = (
        db.query(Order)
        .filter(
            Order.merchant_id == merchant_id,
            (Order.status == "COMPLETED") | (Order.payment_status == "PAID")
        )
        .all()
    )

    # 4. Fetch negotiations for this merchant
    negotiations = (
        db.query(Negotiation)
        .filter(Negotiation.merchant_id == merchant_id)
        .all()
    )

    product_reports = []
    total_units = 0
    reserved_units = 0

    for p in products:
        inv = inventory_map.get(p.id)
        raw_quantity = inv.quantity if inv else 0
        raw_reserved = inv.reserved_quantity if inv else 0
        
        # Ensure available quantity is never negative
        available_quantity = max(0, raw_quantity - raw_reserved)
        total_units += raw_quantity
        reserved_units += raw_reserved

        # Sales velocity for this product
        p_orders = [o for o in completed_orders if o.product_id == p.id]
        units_sold = sum((o.quantity for o in p_orders), 0)
        orders_count = len(p_orders)

        period_decimal = Decimal(str(max(1, analysis_period_days)))
        units_per_day = (Decimal(str(units_sold)) / period_decimal).quantize(Decimal("0.01"))
        units_per_week = (units_per_day * Decimal("7.00")).quantize(Decimal("0.01"))

        # Days / Weeks of stock cover
        if units_per_day > Decimal("0.00"):
            days_of_stock = (Decimal(str(available_quantity)) / units_per_day).quantize(Decimal("0.01"))
            weeks_of_stock = (days_of_stock / Decimal("7.00")).quantize(Decimal("0.01"))
        else:
            days_of_stock = None
            weeks_of_stock = None

        # Stock status classification
        if available_quantity <= STOCK_OUT_OF_STOCK_THRESHOLD:
            stock_status = "OUT_OF_STOCK"
        elif available_quantity <= STOCK_CRITICAL_THRESHOLD:
            stock_status = "CRITICAL"
        elif available_quantity <= STOCK_LOW_THRESHOLD:
            stock_status = "LOW"
        elif days_of_stock is not None and days_of_stock > DAYS_OF_STOCK_OVERSTOCKED_THRESHOLD:
            stock_status = "OVERSTOCKED"
        elif units_sold == 0 and available_quantity > 0:
            stock_status = "NO_SALES"
        else:
            stock_status = "HEALTHY"

        # Restock priority rules
        if stock_status == "OUT_OF_STOCK" or (days_of_stock is not None and days_of_stock <= DAYS_OF_STOCK_HIGH_PRIORITY_THRESHOLD):
            restock_priority = "HIGH"
        elif days_of_stock is not None and days_of_stock <= DAYS_OF_STOCK_MEDIUM_PRIORITY_THRESHOLD:
            restock_priority = "MEDIUM"
        elif days_of_stock is not None and days_of_stock > DAYS_OF_STOCK_MEDIUM_PRIORITY_THRESHOLD:
            restock_priority = "LOW"
        else:
            # When velocity is 0
            if stock_status in ["OUT_OF_STOCK", "CRITICAL"]:
                restock_priority = "HIGH"
            elif stock_status == "LOW":
                restock_priority = "MEDIUM"
            else:
                restock_priority = "NO_DATA"

        # Negotiation demand for this product
        p_negs = [n for n in negotiations if n.product_id == p.id]
        negs_count = len(p_negs)
        acc_count = len([n for n in p_negs if n.status == "ACCEPTED"])
        acc_rate = (
            (Decimal(str(acc_count)) / Decimal(str(negs_count)) * Decimal("100")).quantize(Decimal("0.01"))
            if negs_count > 0 else Decimal("0.00")
        )

        # High Demand + Low Stock Detection
        if negs_count >= HIGH_DEMAND_NEGOTIATION_COUNT_THRESHOLD and stock_status in ["CRITICAL", "OUT_OF_STOCK", "LOW"]:
            demand_inventory_status = "HIGH_DEMAND_LOW_STOCK"
        else:
            demand_inventory_status = "NORMAL"

        product_reports.append({
            "product_id": p.id,
            "product_name": p.name,
            "listed_price": Decimal(str(p.price)).quantize(Decimal("0.01")),
            "cost_price": Decimal(str(p.cost_price)).quantize(Decimal("0.01")),
            "stock": {
                "total": raw_quantity,
                "reserved": raw_reserved,
                "available": available_quantity,
                "status": stock_status,
            },
            "sales": {
                "units_sold": units_sold,
                "orders": orders_count,
                "units_per_day": units_per_day,
                "units_per_week": units_per_week,
            },
            "stock_cover": {
                "days": days_of_stock,
                "weeks": weeks_of_stock,
            },
            "negotiation": {
                "negotiations": negs_count,
                "accepted": acc_count,
                "acceptance_rate": acc_rate,
            },
            "restock_priority": restock_priority,
            "demand_inventory_status": demand_inventory_status,
        })

    # Summary metrics
    available_units = max(0, total_units - reserved_units)
    low_stock_products = len([
        p for p in product_reports
        if p["stock"]["status"] in ["LOW", "CRITICAL"]
    ])
    out_of_stock_products = len([
        p for p in product_reports
        if p["stock"]["status"] == "OUT_OF_STOCK"
    ])
    overstocked_products = len([
        p for p in product_reports
        if p["stock"]["status"] == "OVERSTOCKED"
    ])

    # Sort products: HIGH priority first, then MEDIUM, then LOW / NO_DATA
    priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "NO_DATA": 3}
    product_reports.sort(key=lambda x: (
        priority_order.get(x["restock_priority"], 99),
        x["stock_cover"]["days"] if x["stock_cover"]["days"] is not None else Decimal("999999")
    ))

    return {
        "merchant_id": merchant_id,
        "analysis_period_days": analysis_period_days,
        "summary": {
            "total_products": len(products),
            "total_units": total_units,
            "reserved_units": reserved_units,
            "available_units": available_units,
            "low_stock_products": low_stock_products,
            "out_of_stock_products": out_of_stock_products,
            "overstocked_products": overstocked_products,
        },
        "products": product_reports,
    }


def get_low_stock_products(db: Session, merchant_id: str) -> list[dict]:
    """
    Returns only low and out-of-stock products for the merchant.
    """
    full_analytics = get_merchant_inventory_analytics(db, merchant_id)
    return [
        p for p in full_analytics["products"]
        if p["stock"]["status"] in ["OUT_OF_STOCK", "CRITICAL", "LOW"]
    ]


def get_restock_priority_products(db: Session, merchant_id: str) -> list[dict]:
    """
    Returns products requiring restock (HIGH or MEDIUM priority).
    """
    full_analytics = get_merchant_inventory_analytics(db, merchant_id)
    return [
        p for p in full_analytics["products"]
        if p["restock_priority"] in ["HIGH", "MEDIUM"]
    ]
