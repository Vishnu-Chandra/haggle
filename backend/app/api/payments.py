from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.config import settings

from app.db.database import get_db

from app.models.order import Order
from app.models.payment import Payment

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
            Payment.razorpay_order_id
            == request.razorpay_order_id
        )
        .first()
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment record not found"
        )

    try:
        razorpay_payment = verify_payment(
            razorpay_order_id=request.razorpay_order_id,
            razorpay_payment_id=request.razorpay_payment_id,
            razorpay_signature=request.razorpay_signature,
            expected_amount=payment.amount
        )
    except Exception as e:
        payment.status = "FAILED"
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Payment verification failed: {str(e)}"
        )

    payment.razorpay_payment_id = (
        request.razorpay_payment_id
    )

    payment.status = "VERIFIED"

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

    order.payment_status = "PAID"
    order.status = "COMPLETED"

    db.commit()

    return {
        "status": "SUCCESS",
        "payment_id": payment.id,
        "order_id": order.id,
        "order_status": order.status,
        "payment_status": order.payment_status
    }