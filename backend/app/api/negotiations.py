from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db

from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent

from app.schemas.negotiation import (
    NegotiationRequest,
    NegotiationResponse
)

from app.services.negotiation_service import (
    validate_offer,
    generate_counter_offer
)


router = APIRouter(
    prefix="/api/v1/negotiations",
    tags=["negotiations"]
)


def sanitize_payload(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: sanitize_payload(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_payload(i) for i in obj]
    return obj


@router.post(
    "/",
    response_model=NegotiationResponse
)
def negotiate(
    request: NegotiationRequest,
    db: Session = Depends(get_db)
):

    # 1. FIND PRODUCT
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
            detail="Product not found"
        )

    # 2. FIND INVENTORY
    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.product_id == product.id
        )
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

    if request.quantity > available_quantity:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Insufficient inventory",
                "available": available_quantity
            }
        )

    # 3. FIND MERCHANT POLICY
    policy = (
        db.query(MerchantPolicy)
        .filter(
            MerchantPolicy.merchant_id == product.merchant_id
        )
        .first()
    )

    if not policy:
        raise HTTPException(
            status_code=404,
            detail="Merchant policy not configured"
        )

    # 4. CREATE NEGOTIATION
    negotiation = Negotiation(
        merchant_id=product.merchant_id,
        product_id=product.id,
        buyer_session_id="demo-buyer",
        status="ACTIVE"
    )

    db.add(negotiation)
    db.flush()

    # 5. AUDIT — NEGOTIATION STARTED
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="NEGOTIATION_STARTED",
            actor="BUYER_AGENT",
            payload={
                "product_id": product.id,
                "quantity": request.quantity,
                "buyer_price": str(request.buyer_price)
            }
        )
    )

    # 6. AUDIT — INVENTORY CHECK
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="INVENTORY_CHECK",
            actor="SYSTEM",
            payload={
                "requested_quantity": request.quantity,
                "available_quantity": available_quantity,
                "passed": True
            }
        )
    )

    # 7. NEGOTIATION DISABLED
    if not policy.negotiation_enabled:
        negotiation.status = "REJECTED"

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="NEGOTIATION_REJECTED",
                actor="POLICY_ENGINE",
                payload={
                    "reason": "negotiation_disabled"
                }
            )
        )

        db.commit()

        return NegotiationResponse(
            negotiation_id=negotiation.id,
            status="REJECT",
            product_id=product.id,
            original_price=product.price,
            buyer_price=request.buyer_price,
            counter_price=None,
            discount_percent=None,
            margin_percent=None,
            reason="negotiation_disabled",
            checks=[],
            violations=[]
        )

    # 8. VALIDATE BUYER OFFER
    validation = validate_offer(
        original_price=product.price,
        cost_price=product.cost_price,
        offered_price=request.buyer_price,
        max_discount_percent=policy.max_discount_percent,
        min_margin_percent=policy.min_margin_percent,
        max_order_value=policy.max_order_value
    )

    # 9. AUDIT — POLICY EVALUATION
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="POLICY_EVALUATION",
            actor="POLICY_ENGINE",
            payload=sanitize_payload({
                "checks": validation["checks"],
                "violations": validation["violations"],
                "discount_percent": str(validation["discount_percent"]),
                "margin_percent": str(validation["margin_percent"])
            })
        )
    )

    # 10. ACCEPT
    if validation["status"] == "ACCEPT":
        negotiation.status = "ACCEPTED"

        offer = Offer(
            negotiation_id=negotiation.id,
            original_price=product.price,
            buyer_price=request.buyer_price,
            offered_price=request.buyer_price,
            discount_percent=validation["discount_percent"],
            margin_percent=validation["margin_percent"],
            status="ACCEPTED",
            reason=validation["reason"]
        )

        db.add(offer)

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="OFFER_ACCEPTED",
                actor="POLICY_ENGINE",
                payload={
                    "price": str(request.buyer_price)
                }
            )
        )

        db.commit()

        return NegotiationResponse(
            negotiation_id=negotiation.id,
            status="ACCEPT",
            product_id=product.id,
            original_price=product.price,
            buyer_price=request.buyer_price,
            counter_price=None,
            discount_percent=validation["discount_percent"],
            margin_percent=validation["margin_percent"],
            reason=validation["reason"],
            checks=validation["checks"],
            violations=validation["violations"]
        )

    # 11. GENERATE COUNTER OFFER
    counter = generate_counter_offer(
        original_price=product.price,
        cost_price=product.cost_price,
        buyer_price=request.buyer_price,
        max_discount_percent=policy.max_discount_percent,
        min_margin_percent=policy.min_margin_percent,
        max_order_value=policy.max_order_value
    )

    # 12. SAVE COUNTER OFFER
    if counter["status"] == "COUNTER":
        negotiation.status = "COUNTERED"

        offer = Offer(
            negotiation_id=negotiation.id,
            original_price=product.price,
            buyer_price=request.buyer_price,
            offered_price=counter["counter_price"],
            discount_percent=counter["discount_percent"],
            margin_percent=counter["margin_percent"],
            status="COUNTERED",
            reason=counter["reason"]
        )

        db.add(offer)

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="COUNTER_OFFER_GENERATED",
                actor="NEGOTIATION_ENGINE",
                payload={
                    "buyer_price": str(request.buyer_price),
                    "counter_price": str(counter["counter_price"]),
                    "discount_percent": str(counter["discount_percent"]),
                    "margin_percent": str(counter["margin_percent"])
                }
            )
        )

    # 13. REJECT
    else:
        negotiation.status = "REJECTED"

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="OFFER_REJECTED",
                actor="NEGOTIATION_ENGINE",
                payload={
                    "reason": counter["reason"]
                }
            )
        )

    # 14. SAVE EVERYTHING
    db.commit()

    # 15. RESPONSE
    return NegotiationResponse(
        negotiation_id=negotiation.id,
        status=counter["status"],
        product_id=product.id,
        original_price=product.price,
        buyer_price=request.buyer_price,
        counter_price=counter.get("counter_price"),
        discount_percent=counter.get("discount_percent"),
        margin_percent=counter.get("margin_percent"),
        reason=counter["reason"],
        checks=validation["checks"],
        violations=validation["violations"]
    )


@router.get("/{negotiation_id}/audit")
def get_negotiation_audit(
    negotiation_id: str,
    db: Session = Depends(get_db)
):

    negotiation = (
        db.query(Negotiation)
        .filter(
            Negotiation.id == negotiation_id
        )
        .first()
    )

    if not negotiation:
        raise HTTPException(
            status_code=404,
            detail="Negotiation not found"
        )

    events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.negotiation_id == negotiation_id
        )
        .order_by(
            AuditEvent.created_at.asc()
        )
        .all()
    )

    return {
        "negotiation_id": negotiation.id,
        "status": negotiation.status,
        "events": [
            {
                "event_type": event.event_type,
                "actor": event.actor,
                "payload": event.payload,
                "created_at": event.created_at
            }
            for event in events
        ]
    }
