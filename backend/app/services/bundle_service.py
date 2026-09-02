from decimal import Decimal
from typing import List, Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.bundle import Bundle, BundleItem
from app.models.audit import AuditEvent
from app.services.bundle_engine import evaluate_bundle


def create_merchant_bundle(
    db: Session,
    merchant_id: str,
    name: str,
    product_ids: List[str]
) -> dict:
    """
    Creates an authoritative merchant bundle with deterministic pricing.
    """
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")

    # 1. Minimum 2 distinct products required
    unique_product_ids = list(dict.fromkeys(product_ids))
    if len(unique_product_ids) < 2:
        raise HTTPException(
            status_code=400,
            detail="A bundle requires at least two distinct products."
        )

    # 2. Fetch products and verify merchant ownership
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
        if p.merchant_id != merchant_id:
            raise HTTPException(
                status_code=400,
                detail="All products in the bundle must belong to the merchant."
            )
        if not p.active:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot bundle inactive product: {p.name}"
            )

    # 3. Verify merchant policy allows bundles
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
    elif not policy.bundle_enabled:
        raise HTTPException(
            status_code=400,
            detail="Bundle creation is disabled by merchant policy."
        )

    # 4. Inventory safety check (cannot create bundle if any item is OUT_OF_STOCK)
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

    # 5. Deterministic bundle pricing
    if len(products) == 2:
        res = evaluate_bundle(products[0], products[1], policy)
        if res.get("status") != "ACCEPT":
            raise HTTPException(
                status_code=400,
                detail=res.get("message", "Bundle price exceeds policy limits.")
            )
        original_price = Decimal(str(res["original_total"])).quantize(Decimal("0.01"))
        bundle_price = Decimal(str(res["bundle_price"])).quantize(Decimal("0.01"))
        discount_percent = Decimal(str(res["discount_percent"])).quantize(Decimal("0.01"))
        savings = Decimal(str(res["savings"])).quantize(Decimal("0.01"))
    else:
        # Multi-item bundle calculation
        combined_original = sum((Decimal(str(p.price)) for p in products), Decimal("0.00"))
        combined_cost = sum((Decimal(str(p.cost_price)) for p in products), Decimal("0.00"))
        max_discount_floor = (combined_original * (Decimal("1.00") - Decimal(str(policy.max_discount_percent)) / Decimal("100.00"))).quantize(Decimal("0.01"))
        min_margin_floor = (combined_cost / (Decimal("1.00") - Decimal(str(policy.min_margin_percent)) / Decimal("100.00"))).quantize(Decimal("0.01"))
        bundle_price = max(max_discount_floor, min_margin_floor)
        if bundle_price > Decimal(str(policy.max_order_value)):
            raise HTTPException(
                status_code=400,
                detail="Bundle total exceeds the merchant's maximum order value."
            )
        original_price = combined_original.quantize(Decimal("0.01"))
        savings = (original_price - bundle_price).quantize(Decimal("0.01"))
        discount_percent = ((savings / original_price) * Decimal("100.00")).quantize(Decimal("0.01"))

    # 6. Persist Bundle & BundleItem records
    bundle = Bundle(
        merchant_id=merchant_id,
        name=name.strip(),
        active=True,
        bundle_price=bundle_price,
        original_price=original_price,
        discount_percent=discount_percent
    )
    db.add(bundle)
    db.flush()

    for p in products:
        item = BundleItem(
            bundle_id=bundle.id,
            product_id=p.id,
            quantity=1
        )
        db.add(item)

    # 7. Record Audit Event
    audit = AuditEvent(
        event_type="BUNDLE_CREATED",
        actor="MERCHANT",
        payload={
            "bundle_id": bundle.id,
            "merchant_id": merchant_id,
            "name": bundle.name,
            "product_ids": unique_product_ids,
            "original_price": str(original_price),
            "bundle_price": str(bundle_price),
            "discount_percent": str(discount_percent),
        }
    )
    db.add(audit)
    db.commit()
    db.refresh(bundle)

    return _format_bundle_response(bundle)


def list_merchant_bundles(db: Session, merchant_id: str) -> List[dict]:
    """
    Returns all bundles for a merchant with strict isolation.
    """
    bundles = (
        db.query(Bundle)
        .filter(Bundle.merchant_id == merchant_id)
        .order_by(Bundle.created_at.desc())
        .all()
    )
    return [_format_bundle_response(b) for b in bundles]


def update_merchant_bundle(
    db: Session,
    merchant_id: str,
    bundle_id: str,
    active: Optional[bool] = None,
    name: Optional[str] = None
) -> dict:
    """
    Updates a merchant's bundle status (activate/deactivate) or name.
    """
    bundle = (
        db.query(Bundle)
        .filter(Bundle.id == bundle_id, Bundle.merchant_id == merchant_id)
        .first()
    )
    if not bundle:
        raise HTTPException(
            status_code=404,
            detail="Bundle not found"
        )

    if active is not None and bundle.active != active:
        bundle.active = active
        event_type = "BUNDLE_ACTIVATED" if active else "BUNDLE_DEACTIVATED"
        audit = AuditEvent(
            event_type=event_type,
            actor="MERCHANT",
            payload={
                "bundle_id": bundle.id,
                "merchant_id": merchant_id,
                "name": bundle.name,
                "active": active,
            }
        )
        db.add(audit)

    if name is not None and name.strip():
        bundle.name = name.strip()

    db.commit()
    db.refresh(bundle)
    return _format_bundle_response(bundle)


def get_merchant_recent_actions(db: Session, merchant_id: str, limit: int = 20) -> List[dict]:
    """
    Returns recent merchant actions derived from AuditEvents.
    """
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.actor == "MERCHANT")
        .order_by(AuditEvent.created_at.desc())
        .all()
    )

    actions = []
    for ev in events:
        payload = ev.payload or {}
        if payload.get("merchant_id") == merchant_id:
            title = "Merchant Action"
            description = ""
            if ev.event_type == "BUNDLE_CREATED":
                name = payload.get("name", "Bundle")
                price = payload.get("bundle_price", "")
                title = f"Created Bundle \"{name}\""
                description = f"Activated bundle with policy-approved price ₹{price}."
            elif ev.event_type == "BUNDLE_DEACTIVATED":
                name = payload.get("name", "Bundle")
                title = f"Deactivated Bundle \"{name}\""
                description = "Bundle deactivated from public storefront."
            elif ev.event_type == "BUNDLE_ACTIVATED":
                name = payload.get("name", "Bundle")
                title = f"Reactivated Bundle \"{name}\""
                description = "Bundle reactivated for storefront promotion."

            actions.append({
                "id": ev.id,
                "action_type": ev.event_type,
                "title": title,
                "description": description,
                "created_at": ev.created_at,
                "payload": payload,
            })

            if len(actions) >= limit:
                break

    return actions


def _format_bundle_response(bundle: Bundle) -> dict:
    products_list = []
    for item in bundle.items:
        prod_name = item.product.name if item.product else "Unknown Product"
        prod_price = item.product.price if item.product else Decimal("0.00")
        products_list.append({
            "id": item.product_id,
            "name": prod_name,
            "price": Decimal(str(prod_price)).quantize(Decimal("0.01")),
            "quantity": item.quantity,
        })

    orig_price = Decimal(str(bundle.original_price)).quantize(Decimal("0.01"))
    b_price = Decimal(str(bundle.bundle_price)).quantize(Decimal("0.01"))
    savings = (orig_price - b_price).quantize(Decimal("0.01"))
    disc_pct = Decimal(str(bundle.discount_percent)).quantize(Decimal("0.01"))

    return {
        "bundle_id": bundle.id,
        "merchant_id": bundle.merchant_id,
        "name": bundle.name,
        "products": products_list,
        "original_price": orig_price,
        "bundle_price": b_price,
        "savings": savings,
        "discount_percent": disc_pct,
        "active": bundle.active,
        "created_at": bundle.created_at,
    }
