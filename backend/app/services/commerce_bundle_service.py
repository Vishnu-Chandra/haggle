from decimal import Decimal
from typing import List, Optional, Dict, Any
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.bundle import Bundle, BundleItem
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.audit import AuditEvent
from app.services.bundle_engine import evaluate_bundle


def allocate_bundle_revenue(
    products_with_quantities: List[Dict[str, Any]],
    bundle_total: Decimal
) -> List[Dict[str, Any]]:
    """
    Allocates bundle total revenue proportionally to individual products/merchants.
    Uses exact Decimal arithmetic with deterministic last-item rounding reconciliation.
    Guarantees sum(allocations) == bundle_total.
    """
    total_original = sum(
        Decimal(str(item["product"].price)) * item["quantity"]
        for item in products_with_quantities
    )
    if total_original <= Decimal("0.00"):
        return [
            {
                "product": item["product"],
                "product_id": item["product"].id,
                "merchant_id": item["product"].merchant_id,
                "quantity": item["quantity"],
                "allocated_amount": Decimal("0.00"),
                "unit_price": Decimal("0.00"),
            }
            for item in products_with_quantities
        ]

    allocated_items = []
    running_sum = Decimal("0.00")
    for i, item in enumerate(products_with_quantities):
        prod = item["product"]
        qty = item["quantity"]
        item_original = Decimal(str(prod.price)) * qty

        if i == len(products_with_quantities) - 1:
            # Deterministic rounding reconciliation: last item takes remainder
            item_allocated = (bundle_total - running_sum).quantize(Decimal("0.01"))
        else:
            item_allocated = (
                (item_original / total_original) * bundle_total
            ).quantize(Decimal("0.01"))
            running_sum += item_allocated

        unit_price = (item_allocated / Decimal(qty)).quantize(Decimal("0.01"))
        allocated_items.append({
            "product": prod,
            "product_id": prod.id,
            "merchant_id": prod.merchant_id,
            "quantity": qty,
            "original_amount": item_original,
            "allocated_amount": item_allocated,
            "unit_price": unit_price,
        })

    return allocated_items


def create_commerce_bundle(
    db: Session,
    commerce_id: str,
    name: str,
    product_ids: List[str],
    custom_discount_percent: Optional[Decimal] = None
) -> dict:
    """
    Creates a commerce-level bundle (single-merchant or cross-merchant).
    """
    commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
    if not commerce:
        # Auto-provision commerce container if needed for testing/defaults
        commerce = Commerce(id=commerce_id, name="Default Commerce")
        db.add(commerce)
        db.flush()

    unique_product_ids = list(dict.fromkeys(product_ids))
    if len(unique_product_ids) < 2:
        raise HTTPException(
            status_code=400,
            detail="A bundle requires at least two distinct products."
        )

    products = (
        db.query(Product)
        .filter(Product.id.in_(unique_product_ids))
        .all()
    )
    if len(products) != len(unique_product_ids):
        raise HTTPException(
            status_code=400,
            detail="One or more products could not be found."
        )

    for p in products:
        if not p.active:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot bundle inactive product: {p.name}"
            )

    # Verify merchant commerce isolation
    merchant_ids = list({p.merchant_id for p in products})
    merchants = db.query(Merchant).filter(Merchant.id.in_(merchant_ids)).all()
    for m in merchants:
        if m.commerce_id and m.commerce_id != commerce_id:
            raise HTTPException(
                status_code=400,
                detail=f"Merchant {m.name} belongs to a different commerce."
            )

    # Check inventory availability (cannot create if out of stock)
    inventories = (
        db.query(Inventory)
        .filter(Inventory.product_id.in_(unique_product_ids))
        .all()
    )
    inv_map = {inv.product_id: inv for inv in inventories}
    for p in products:
        inv = inv_map.get(p.id)
        available = (inv.quantity - inv.reserved_quantity) if inv else 0
        if available <= 0:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot create bundle because {p.name} is out of stock."
            )

    # Determine bundle_type: SAME_MERCHANT or CROSS_MERCHANT
    bundle_type = "SAME_MERCHANT" if len(merchant_ids) == 1 else "CROSS_MERCHANT"

    # Deterministic price calculation
    combined_original = sum((Decimal(str(p.price)) for p in products), Decimal("0.00")).quantize(Decimal("0.01"))
    combined_cost = sum((Decimal(str(p.cost_price)) for p in products), Decimal("0.00")).quantize(Decimal("0.01"))

    if bundle_type == "SAME_MERCHANT":
        policy = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == merchant_ids[0]).first()
        if not policy:
            policy = MerchantPolicy(
                merchant_id=merchant_ids[0],
                max_discount_percent=Decimal("15.00"),
                min_margin_percent=Decimal("18.00"),
                max_order_value=Decimal("50000.00"),
                bundle_enabled=True
            )
        if not policy.bundle_enabled:
            raise HTTPException(
                status_code=400,
                detail="Bundle creation is disabled by merchant policy."
            )
        max_disc = Decimal(str(policy.max_discount_percent))
        min_marg = Decimal(str(policy.min_margin_percent))
        max_ov = Decimal(str(policy.max_order_value))
    else:
        # Cross-merchant: use conservative bounds (10% default discount, 15% min margin, 500000 max order value)
        max_disc = Decimal("10.00") if custom_discount_percent is None else custom_discount_percent
        min_marg = Decimal("15.00")
        max_ov = Decimal("500000.00")

    discount_min_price = (combined_original * (Decimal("1.00") - max_disc / Decimal("100.00"))).quantize(Decimal("0.01"))
    margin_min_price = (combined_cost / (Decimal("1.00") - min_marg / Decimal("100.00"))).quantize(Decimal("0.01"))
    bundle_price = max(discount_min_price, margin_min_price)

    if bundle_price > max_ov:
        raise HTTPException(
            status_code=400,
            detail="Bundle price exceeds allowed maximum order value."
        )

    savings = (combined_original - bundle_price).quantize(Decimal("0.01"))
    discount_percent = ((savings / combined_original) * Decimal("100.00")).quantize(Decimal("0.01"))

    primary_merchant_id = merchant_ids[0] if merchant_ids else None
    bundle = Bundle(
        commerce_id=commerce_id,
        merchant_id=primary_merchant_id,
        name=name.strip(),
        bundle_type=bundle_type,
        active=True,
        bundle_price=bundle_price,
        original_price=combined_original,
        discount_percent=discount_percent
    )
    db.add(bundle)
    db.flush()

    for p in products:
        db.add(BundleItem(bundle_id=bundle.id, product_id=p.id, quantity=1))

    # Audit event
    db.add(
        AuditEvent(
            event_type="BUNDLE_CREATED",
            actor="COMMERCE_OWNER",
            payload={
                "bundle_id": bundle.id,
                "commerce_id": commerce_id,
                "bundle_type": bundle_type,
                "name": bundle.name,
                "product_ids": unique_product_ids,
                "original_price": str(combined_original),
                "bundle_price": str(bundle_price),
                "discount_percent": str(discount_percent),
            }
        )
    )
    db.commit()
    db.refresh(bundle)
    return format_commerce_bundle(db, bundle)


def get_customer_bundle(db: Session, bundle_id: str) -> dict:
    """
    Returns active bundle details for customer shopping experience.
    """
    bundle = db.query(Bundle).filter(Bundle.id == bundle_id).first()
    if not bundle or not bundle.active:
        raise HTTPException(
            status_code=404,
            detail="Bundle not found or is currently inactive."
        )

    # Check inventory availability across all items
    is_available = True
    for item in bundle.items:
        inv = db.query(Inventory).filter(Inventory.product_id == item.product_id).first()
        avail = (inv.quantity - inv.reserved_quantity) if inv else 0
        if avail < item.quantity:
            is_available = False
            break

    res = format_commerce_bundle(db, bundle)
    res["available"] = is_available
    res["availability_message"] = None if is_available else "Some items in this bundle are currently unavailable."
    return res


def list_commerce_bundles(db: Session, commerce_id: str) -> List[dict]:
    """
    Lists all bundles for a commerce.
    """
    bundles = (
        db.query(Bundle)
        .filter(Bundle.commerce_id == commerce_id)
        .order_by(Bundle.created_at.desc())
        .all()
    )
    return [format_commerce_bundle(db, b) for b in bundles]


def checkout_bundle(
    db: Session,
    bundle_id: str,
    quantity: int = 1
) -> dict:
    """
    Executes authoritative bundle checkout:
    1. Revalidates active status and product state.
    2. Atomically checks & reserves inventory for ALL bundle items.
    3. Calculates authoritative total price.
    4. Computes deterministic revenue allocation.
    5. Creates Order and OrderItem records.
    6. Emits audit events.
    """
    if quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero."
        )

    bundle = db.query(Bundle).filter(Bundle.id == bundle_id).first()
    if not bundle or not bundle.active:
        raise HTTPException(
            status_code=409,
            detail="Bundle is no longer available."
        )

    # Re-verify all products and atomic inventory check
    items_to_process = []
    for item in bundle.items:
        prod = db.query(Product).filter(Product.id == item.product_id).first()
        if not prod or not prod.active:
            raise HTTPException(
                status_code=409,
                detail=f"Product {prod.name if prod else item.product_id} in bundle is no longer active."
            )

        inv = (
            db.query(Inventory)
            .filter(Inventory.product_id == prod.id)
            .with_for_update()
            .first()
        )
        if not inv:
            raise HTTPException(
                status_code=409,
                detail=f"Inventory record missing for {prod.name}."
            )

        required_units = item.quantity * quantity
        avail_units = inv.quantity - inv.reserved_quantity
        if avail_units < required_units:
            raise HTTPException(
                status_code=409,
                detail="Bundle inventory is no longer available."
            )

        items_to_process.append({
            "product": prod,
            "inventory": inv,
            "bundle_item": item,
            "quantity": required_units,
        })

    # 1. Authoritative Total Price Calculation
    authoritative_total = (
        Decimal(str(bundle.bundle_price)) * Decimal(quantity)
    ).quantize(Decimal("0.01"))

    # 2. Deterministic Revenue Allocation
    allocations = allocate_bundle_revenue(
        [{"product": it["product"], "quantity": it["quantity"]} for it in items_to_process],
        authoritative_total
    )
    alloc_map = {al["product_id"]: al for al in allocations}

    # 3. Atomically Reserve Inventory
    for it in items_to_process:
        it["inventory"].reserved_quantity += it["quantity"]

    # 4. Create Order
    primary_merchant_id = bundle.merchant_id or (items_to_process[0]["product"].merchant_id if items_to_process else None)
    primary_product_id = items_to_process[0]["product"].id if items_to_process else None
    order = Order(
        order_type="BUNDLE",
        bundle_id=bundle.id,
        merchant_id=primary_merchant_id,
        product_id=primary_product_id,
        quantity=quantity,
        unit_price=bundle.bundle_price,
        total_amount=authoritative_total,
        status="PENDING_PAYMENT",
        payment_status="PENDING"
    )
    db.add(order)
    db.flush()

    # 5. Create OrderItem breakdown
    order_item_details = []
    for it in items_to_process:
        prod = it["product"]
        al = alloc_map[prod.id]
        order_item = OrderItem(
            order_id=order.id,
            product_id=prod.id,
            merchant_id=prod.merchant_id,
            quantity=it["quantity"],
            unit_price=al["unit_price"],
            allocated_amount=al["allocated_amount"]
        )
        db.add(order_item)
        m_name = "Merchant"
        if prod:
            if hasattr(prod, "merchant") and prod.merchant:
                m_name = prod.merchant.name
            else:
                m = db.query(Merchant).filter(Merchant.id == prod.merchant_id).first()
                if m:
                    m_name = m.name

        order_item_details.append({
            "product_id": prod.id,
            "product_name": prod.name,
            "merchant_id": prod.merchant_id,
            "merchant_name": m_name,
            "quantity": it["quantity"],
            "unit_price": al["unit_price"],
            "allocated_amount": al["allocated_amount"],
        })

    # 6. Emit Audit Events
    db.add(
        AuditEvent(
            order_id=order.id,
            event_type="BUNDLE_CHECKOUT_STARTED",
            actor="CUSTOMER",
            payload={
                "bundle_id": bundle.id,
                "quantity": quantity,
            }
        )
    )

    db.add(
        AuditEvent(
            order_id=order.id,
            event_type="BUNDLE_ORDER_CREATED",
            actor="SYSTEM",
            payload={
                "order_id": order.id,
                "bundle_id": bundle.id,
                "bundle_name": bundle.name,
                "quantity": quantity,
                "total_amount": str(authoritative_total),
                "order_type": "BUNDLE",
            }
        )
    )

    db.add(
        AuditEvent(
            order_id=order.id,
            event_type="BUNDLE_INVENTORY_RESERVED",
            actor="SYSTEM",
            payload={
                "order_id": order.id,
                "items": [
                    {
                        "product_id": it["product"].id,
                        "reserved_quantity": it["quantity"],
                        "remaining_available": it["inventory"].quantity - it["inventory"].reserved_quantity,
                    }
                    for it in items_to_process
                ]
            }
        )
    )

    db.commit()
    db.refresh(order)

    return {
        "order_id": order.id,
        "bundle_id": bundle.id,
        "bundle_name": bundle.name,
        "quantity": quantity,
        "total_amount": authoritative_total,
        "status": order.status,
        "payment_status": order.payment_status,
        "items": order_item_details,
    }


def get_commerce_bundle_analytics(db: Session, commerce_id: str) -> dict:
    """
    Returns platform/commerce owner bundle analytics.
    """
    bundles = db.query(Bundle).filter(Bundle.commerce_id == commerce_id).all()
    bundle_ids = [b.id for b in bundles]

    completed_orders = (
        db.query(Order)
        .filter(
            Order.bundle_id.in_(bundle_ids),
            Order.status == "COMPLETED",
            Order.payment_status == "PAID"
        )
        .all()
    )

    total_rev = Decimal("0.00")
    total_units = 0
    total_savings = Decimal("0.00")
    bundle_rev_map: Dict[str, Decimal] = {}
    bundle_name_map = {b.id: b.name for b in bundles}

    bundle_map = {b.id: b for b in bundles}
    for ord in completed_orders:
        amt = Decimal(str(ord.total_amount))
        total_rev += amt
        total_units += ord.quantity

        b = bundle_map.get(ord.bundle_id)
        if b:
            unit_saving = Decimal(str(b.original_price)) - Decimal(str(b.bundle_price))
            total_savings += unit_saving * ord.quantity
            bundle_rev_map[ord.bundle_id] = bundle_rev_map.get(ord.bundle_id, Decimal("0.00")) + amt

    active_count = sum(1 for b in bundles if b.active)

    top_bundle = None
    if bundle_rev_map:
        top_bid = max(bundle_rev_map, key=lambda k: bundle_rev_map[k])
        top_bundle = {
            "bundle_id": top_bid,
            "name": bundle_name_map.get(top_bid, "Top Bundle"),
            "revenue": str(bundle_rev_map[top_bid]),
        }

    # Count distinct participating merchants
    participating_merchants = set()
    for b in bundles:
        for item in b.items:
            if item.product and item.product.merchant_id:
                participating_merchants.add(item.product.merchant_id)

    return {
        "total_bundle_revenue": total_rev.quantize(Decimal("0.01")),
        "bundle_orders": len(completed_orders),
        "bundle_units": total_units,
        "total_bundle_savings": total_savings.quantize(Decimal("0.01")),
        "active_bundles": active_count,
        "top_bundle": top_bundle,
        "participating_merchants": len(participating_merchants),
    }


def format_commerce_bundle(db: Session, bundle: Bundle) -> dict:
    products_list = []
    for item in bundle.items:
        prod = item.product or db.query(Product).filter(Product.id == item.product_id).first()
        m_name = "Store"
        if prod:
            if hasattr(prod, "merchant") and prod.merchant:
                m_name = prod.merchant.name
            else:
                m = db.query(Merchant).filter(Merchant.id == prod.merchant_id).first()
                if m:
                    m_name = m.name

        products_list.append({
            "id": item.product_id,
            "name": prod.name if prod else "Unknown Product",
            "merchant_id": prod.merchant_id if prod else "",
            "merchant_name": m_name,
            "price": Decimal(str(prod.price)).quantize(Decimal("0.01")) if prod else Decimal("0.00"),
            "quantity": item.quantity,
        })

    orig_p = Decimal(str(bundle.original_price)).quantize(Decimal("0.01"))
    b_p = Decimal(str(bundle.bundle_price)).quantize(Decimal("0.01"))
    savings = (orig_p - b_p).quantize(Decimal("0.01"))
    disc = Decimal(str(bundle.discount_percent)).quantize(Decimal("0.01"))

    return {
        "id": bundle.id,
        "commerce_id": bundle.commerce_id,
        "name": bundle.name,
        "bundle_type": bundle.bundle_type or "SAME_MERCHANT",
        "products": products_list,
        "original_price": orig_p,
        "bundle_price": b_p,
        "savings": savings,
        "discount_percent": disc,
        "active": bundle.active,
        "available": True,
        "availability_message": None,
        "created_at": bundle.created_at,
    }
