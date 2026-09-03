from decimal import Decimal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session
from app.core.auth_deps import get_current_user, require_order_access
from app.db.database import get_db

from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.audit import AuditEvent

from app.schemas.order import (
    OrderCreate,
    OrderResponse
)


router = APIRouter(
    prefix="/api/v1/orders",
    tags=["orders"]
)


@router.get(
    "/{order_id}",
    response_model=OrderResponse
)
def get_order(
    order_id: str,
    db: Session = Depends(get_db),
    order: Order = Depends(require_order_access)
):
    return order


@router.post(
    "/",
    response_model=OrderResponse
)
def create_order(
    request: OrderCreate,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    order_customer_id = current_user.id if current_user and current_user.role == "CUSTOMER" else (request.customer_id or None)
    # ============================================================
    # PATH A: NEGOTIATED ORDER (negotiation_id provided)
    # ============================================================
    if request.negotiation_id:
        # 1. Find negotiation
        negotiation = (
            db.query(Negotiation)
            .filter(Negotiation.id == request.negotiation_id)
            .first()
        )

        if not negotiation:
            raise HTTPException(
                status_code=404,
                detail="Negotiation not found"
            )

        # 2. Verify negotiation status
        if negotiation.status != "ACCEPTED":
            raise HTTPException(
                status_code=409,
                detail=f"Order can only be created from an accepted negotiation (status is {negotiation.status})"
            )

        # 3. Verify product match if product_id is supplied by client
        if request.product_id and request.product_id != negotiation.product_id:
            raise HTTPException(
                status_code=409,
                detail="Product ID does not match the negotiation product"
            )

        # 4. Idempotency Check (Existing active order for this negotiation)
        existing_order = (
            db.query(Order)
            .filter(
                Order.negotiation_id == negotiation.id,
                Order.status.in_(["PENDING_PAYMENT", "COMPLETED"])
            )
            .first()
        )

        if existing_order:
            return existing_order

        # 5. Find product from database
        product = (
            db.query(Product)
            .filter(
                Product.id == negotiation.product_id,
                Product.active == True
            )
            .first()
        )

        if not product:
            raise HTTPException(
                status_code=404,
                detail="Product not found or inactive"
            )

        # 6. Resolve Authoritative Quantity from Negotiation History
        audit_events = (
            db.query(AuditEvent)
            .filter(AuditEvent.negotiation_id == negotiation.id)
            .all()
        )
        negotiated_quantity = None
        for ev in reversed(audit_events):
            payload = ev.payload or {}
            if isinstance(payload, dict):
                qty = payload.get("quantity")
                if qty is not None:
                    try:
                        parsed = int(qty)
                        if parsed > 0:
                            negotiated_quantity = parsed
                            break
                    except (ValueError, TypeError):
                        pass

        if negotiated_quantity is None:
            negotiated_quantity = 1

        # Reject any client attempt to tamper with negotiated quantity
        if request.quantity is not None and request.quantity != negotiated_quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Requested quantity ({request.quantity}) does not match negotiated quantity ({negotiated_quantity})"
            )

        quantity = negotiated_quantity

        if quantity <= 0:
            raise HTTPException(
                status_code=400,
                detail="Quantity must be greater than zero"
            )

        # 7. Find inventory with row-level locking for concurrency protection
        inventory = (
            db.query(Inventory)
            .filter(Inventory.product_id == product.id)
            .with_for_update()
            .first()
        )

        if not inventory:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        available_quantity = (
            inventory.quantity - inventory.reserved_quantity
        )

        if quantity > available_quantity:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Insufficient inventory",
                    "available_quantity": available_quantity
                }
            )

        # 8. Get authoritative accepted offer from database
        accepted_offer = (
            db.query(Offer)
            .filter(
                Offer.negotiation_id == negotiation.id,
                Offer.status == "ACCEPTED"
            )
            .order_by(Offer.created_at.desc())
            .first()
        )

        if not accepted_offer:
            raise HTTPException(
                status_code=409,
                detail="No accepted offer found"
            )

        # 9. Authoritative Total & Derived Unit Price (offered_price is the total)
        total_amount = Decimal(str(accepted_offer.offered_price)).quantize(Decimal("0.01"))
        unit_price = (total_amount / Decimal(quantity)).quantize(Decimal("0.01"))

        # 10. Reserve inventory
        inventory.reserved_quantity += quantity

        # 11. Create order
        order = Order(
            negotiation_id=negotiation.id,
            merchant_id=negotiation.merchant_id,
            product_id=product.id,
            customer_id=order_customer_id,
            quantity=quantity,
            unit_price=unit_price,
            total_amount=total_amount,
            status="PENDING_PAYMENT",
            payment_status="PENDING"
        )

        db.add(order)
        db.flush()

        # 12. Audit Events
        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                order_id=order.id,
                event_type="ORDER_CREATED",
                actor="SYSTEM",
                payload={
                    "negotiation_id": negotiation.id,
                    "product_id": product.id,
                    "quantity": quantity,
                    "unit_price": str(unit_price),
                    "total_amount": str(total_amount),
                    "order_type": "NEGOTIATED"
                }
            )
        )

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                order_id=order.id,
                event_type="INVENTORY_RESERVED",
                actor="SYSTEM",
                payload={
                    "product_id": product.id,
                    "quantity": quantity,
                    "remaining_available": inventory.quantity - inventory.reserved_quantity
                }
            )
        )

        db.commit()
        db.refresh(order)
        return order

    # ============================================================
    # PATH B: NORMAL CART ORDER (Unnegotiated, product_id provided)
    # ============================================================
    if not request.product_id:
        raise HTTPException(
            status_code=400,
            detail="product_id is required for normal cart checkout"
        )

    quantity = int(request.quantity) if request.quantity is not None else 1
    if quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero"
        )

    # 1. Fetch Product from DB
    product = (
        db.query(Product)
        .filter(
            Product.id == request.product_id,
            Product.active == True
        )
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found or inactive"
        )

    # 2. Check and lock Inventory with row-level locking for concurrency protection
    inventory = (
        db.query(Inventory)
        .filter(Inventory.product_id == product.id)
        .with_for_update()
        .first()
    )

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    available_quantity = inventory.quantity - inventory.reserved_quantity
    if quantity > available_quantity:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Insufficient inventory",
                "available_quantity": available_quantity
            }
        )

    # 3. Authoritative Unit Price from DB Product.price & Calculated Total
    unit_price = Decimal(str(product.price)).quantize(Decimal("0.01"))
    total_amount = (unit_price * Decimal(quantity)).quantize(Decimal("0.01"))

    # 4. Reserve Inventory
    inventory.reserved_quantity += quantity

    # 5. Create Order
    order = Order(
        negotiation_id=None,
        merchant_id=product.merchant_id,
        product_id=product.id,
        customer_id=order_customer_id,
        quantity=quantity,
        unit_price=unit_price,
        total_amount=total_amount,
        status="PENDING_PAYMENT",
        payment_status="PENDING"
    )

    db.add(order)
    db.flush()

    # 6. Audit Events
    db.add(
        AuditEvent(
            negotiation_id=None,
            order_id=order.id,
            event_type="ORDER_CREATED",
            actor="SYSTEM",
            payload={
                "product_id": product.id,
                "quantity": quantity,
                "unit_price": str(unit_price),
                "total_amount": str(total_amount),
                "order_type": "NORMAL"
            }
        )
    )

    db.add(
        AuditEvent(
            negotiation_id=None,
            order_id=order.id,
            event_type="INVENTORY_RESERVED",
            actor="SYSTEM",
            payload={
                "product_id": product.id,
                "quantity": quantity,
                "remaining_available": inventory.quantity - inventory.reserved_quantity
            }
        )
    )

    db.commit()
    db.refresh(order)
    return order