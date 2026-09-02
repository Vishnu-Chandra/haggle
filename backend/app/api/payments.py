from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.config import settings

from app.db.database import get_db

from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.payment import Payment
from app.models.inventory import Inventory
from app.models.audit import AuditEvent

from app.services.payment_service import (
    create_razorpay_order,
    verify_payment
)

from app.schemas.payment import (
    PaymentVerificationRequest
)


router = APIRouter(
    prefix="/api/v1/payments",
    tags=["payments"]
)


@router.post("/orders/{order_id}")
def create_payment(
    order_id: str,
    db: Session = Depends(get_db)
):

    order = (
        db.query(Order)
        .filter(Order.id == order_id)
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order.status != "PENDING_PAYMENT":
        raise HTTPException(
            status_code=409,
            detail="Order is not awaiting payment"
        )

    razorpay_order = create_razorpay_order(
        internal_order_id=order.id,
        amount_rupees=order.total_amount
    )

    payment = Payment(
        order_id=order.id,
        razorpay_order_id=razorpay_order["id"],
        amount=order.total_amount,
        status="CREATED"
    )

    db.add(payment)
    db.flush()

    event_type = "BUNDLE_PAYMENT_CREATED" if order.order_type == "BUNDLE" else "PAYMENT_CREATED"
    db.add(
        AuditEvent(
            negotiation_id=order.negotiation_id,
            order_id=order.id,
            event_type=event_type,
            actor="SYSTEM",
            payload={
                "order_id": order.id,
                "payment_id": payment.id,
                "razorpay_order_id": razorpay_order["id"],
                "amount": str(order.total_amount),
                "currency": "INR",
                "order_type": order.order_type
            }
        )
    )

    db.commit()
    db.refresh(payment)

    return {
        "payment_id": payment.id,
        "internal_order_id": order.id,
        "razorpay_order_id": razorpay_order["id"],
        "amount": str(order.total_amount),
        "currency": "INR",
        "razorpay_key_id": settings.RAZORPAY_KEY_ID
    }


@router.post(
    "/verify"
)
def verify_payment_endpoint(
    request: PaymentVerificationRequest,
    db: Session = Depends(get_db)
):

    payment = (
        db.query(Payment)
        .filter(
            Payment.razorpay_order_id == request.razorpay_order_id
        )
        .first()
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment record not found"
        )

    order = (
        db.query(Order)
        .filter(
            Order.id == payment.order_id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # ---------------------------------------------------------
    # Idempotency: Return existing success without re-decrementing
    # ---------------------------------------------------------
    if payment.status == "VERIFIED":
        return {
            "status": "SUCCESS",
            "payment_id": payment.id,
            "order_id": order.id,
            "order_status": order.status,
            "payment_status": order.payment_status
        }

    try:
        razorpay_payment = verify_payment(
            razorpay_order_id=request.razorpay_order_id,
            razorpay_payment_id=request.razorpay_payment_id,
            razorpay_signature=request.razorpay_signature,
            expected_amount=payment.amount
        )
    except Exception as e:
        payment.status = "FAILED"

        # Release inventory reservation idempotently if order was still pending
        if order.status == "PENDING_PAYMENT":
            if order.order_type == "BUNDLE" or order.bundle_id:
                order_items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
                for item in order_items:
                    inv = db.query(Inventory).filter(Inventory.product_id == item.product_id).first()
                    if inv:
                        inv.reserved_quantity = max(0, inv.reserved_quantity - item.quantity)
                        db.add(
                            AuditEvent(
                                order_id=order.id,
                                event_type="BUNDLE_RESERVATION_RELEASED",
                                actor="SYSTEM",
                                payload={
                                    "product_id": item.product_id,
                                    "quantity": item.quantity,
                                    "remaining_reserved": inv.reserved_quantity
                                }
                            )
                        )
            else:
                inventory = (
                    db.query(Inventory)
                    .filter(Inventory.product_id == order.product_id)
                    .first()
                )
                if inventory:
                    inventory.reserved_quantity = max(0, inventory.reserved_quantity - order.quantity)
                    db.add(
                        AuditEvent(
                            negotiation_id=order.negotiation_id,
                            order_id=order.id,
                            event_type="INVENTORY_RESERVATION_RELEASED",
                            actor="SYSTEM",
                            payload={
                                "product_id": order.product_id,
                                "quantity": order.quantity,
                                "remaining_reserved": inventory.reserved_quantity
                            }
                        )
                    )
            order.status = "FAILED"
            order.payment_status = "FAILED"

        fail_event = "BUNDLE_PAYMENT_FAILED" if (order.order_type == "BUNDLE" or order.bundle_id) else "PAYMENT_FAILED"
        db.add(
            AuditEvent(
                negotiation_id=order.negotiation_id,
                order_id=order.id,
                event_type=fail_event,
                actor="PAYMENT_SERVICE",
                payload={
                    "order_id": order.id,
                    "payment_id": payment.id,
                    "reason": str(e)
                }
            )
        )
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Payment verification failed: {str(e)}"
        )

    # ---------------------------------------------------------
    # Successful Verification
    # ---------------------------------------------------------
    payment.razorpay_payment_id = request.razorpay_payment_id
    payment.status = "VERIFIED"

    order.payment_status = "PAID"
    order.status = "COMPLETED"

    if order.order_type == "BUNDLE" or order.bundle_id:
        order_items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        # Atomic inventory finalization for bundle items
        for item in order_items:
            inv = db.query(Inventory).filter(Inventory.product_id == item.product_id).first()
            if inv:
                inv.quantity -= item.quantity
                inv.reserved_quantity = max(0, inv.reserved_quantity - item.quantity)
                db.add(
                    AuditEvent(
                        order_id=order.id,
                        event_type="BUNDLE_INVENTORY_DECREMENTED",
                        actor="SYSTEM",
                        payload={
                            "product_id": item.product_id,
                            "quantity": item.quantity,
                            "remaining_quantity": inv.quantity
                        }
                    )
                )

        db.add(
            AuditEvent(
                order_id=order.id,
                event_type="BUNDLE_PAYMENT_VERIFIED",
                actor="PAYMENT_SERVICE",
                payload={
                    "order_id": order.id,
                    "payment_id": payment.id,
                    "amount": str(payment.amount),
                    "razorpay_payment_id": request.razorpay_payment_id
                }
            )
        )

        db.add(
            AuditEvent(
                order_id=order.id,
                event_type="BUNDLE_REVENUE_ALLOCATED",
                actor="SYSTEM",
                payload={
                    "order_id": order.id,
                    "bundle_id": order.bundle_id,
                    "total_amount": str(order.total_amount),
                    "allocations": [
                        {
                            "merchant_id": it.merchant_id,
                            "product_id": it.product_id,
                            "allocated_amount": str(it.allocated_amount),
                            "quantity": it.quantity
                        }
                        for it in order_items
                    ]
                }
            )
        )

        db.add(
            AuditEvent(
                order_id=order.id,
                event_type="BUNDLE_ORDER_COMPLETED",
                actor="SYSTEM",
                payload={
                    "order_id": order.id,
                    "bundle_id": order.bundle_id,
                    "total_amount": str(order.total_amount),
                    "quantity": order.quantity
                }
            )
        )
    else:
        # Finalize inventory: deduct physical stock and clear reservation
        inventory = (
            db.query(Inventory)
            .filter(Inventory.product_id == order.product_id)
            .first()
        )

        if inventory:
            inventory.quantity -= order.quantity
            inventory.reserved_quantity = max(0, inventory.reserved_quantity - order.quantity)

        # Audit Events
        db.add(
            AuditEvent(
                negotiation_id=order.negotiation_id,
                order_id=order.id,
                event_type="PAYMENT_VERIFIED",
                actor="PAYMENT_SERVICE",
                payload={
                    "order_id": order.id,
                    "payment_id": payment.id,
                    "amount": str(payment.amount),
                    "razorpay_payment_id": request.razorpay_payment_id
                }
            )
        )

        if inventory:
            db.add(
                AuditEvent(
                    negotiation_id=order.negotiation_id,
                    order_id=order.id,
                    event_type="INVENTORY_DECREMENTED",
                    actor="SYSTEM",
                    payload={
                        "product_id": order.product_id,
                        "quantity": order.quantity,
                        "remaining_quantity": inventory.quantity
                    }
                )
            )

        db.add(
            AuditEvent(
                negotiation_id=order.negotiation_id,
                order_id=order.id,
                event_type="ORDER_COMPLETED",
                actor="SYSTEM",
                payload={
                    "order_id": order.id,
                    "negotiation_id": order.negotiation_id,
                    "total_amount": str(order.total_amount),
                    "quantity": order.quantity
                }
            )
        )

    db.commit()

    return {
        "status": "SUCCESS",
        "payment_id": payment.id,
        "order_id": order.id,
        "order_status": order.status,
        "payment_status": order.payment_status
    }