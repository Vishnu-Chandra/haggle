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

from app.services.conversation_service import (
    generate_negotiation_message
)

from app.services.negotiation_engine import (
    evaluate_negotiation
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
    result = evaluate_negotiation(
        db=db,
        product_id=request.product_id,
        buyer_price=request.buyer_price,
        quantity=request.quantity
    )

    if result["status"] == "ERROR":
        status_code = 404
        if result["message"] == "Insufficient inventory":
            status_code = 409
        raise HTTPException(
            status_code=status_code,
            detail=result["message"]
        )

    # Build LLM context
    llm_context = {
        "decision": result["status"],
        "buyer_price": str(request.buyer_price),
        "counter_price": str(result["counter_price"]) if result.get("counter_price") else None,
        "reason": result["reason"],
        "violations": result.get("violations", []),
        "discount_percent": str(result.get("discount_percent")) if result.get("discount_percent") else None,
        "margin_percent": str(result.get("margin_percent")) if result.get("margin_percent") else None
    }

    # Generate conversational message
    buyer_msg_text = (
        f"The buyer offered ₹{request.buyer_price}. Message: '{request.message}'"
        if request.message
        else f"The buyer offered ₹{request.buyer_price}."
    )
    message = generate_negotiation_message(
        buyer_message=buyer_msg_text,
        policy_output=llm_context
    )


    # Parse string decimals back to Decimal for the Pydantic schema if present
    counter_price = Decimal(result["counter_price"]) if result.get("counter_price") else None
    discount_percent = Decimal(result["discount_percent"]) if result.get("discount_percent") else None
    margin_percent = Decimal(result["margin_percent"]) if result.get("margin_percent") else None
    original_price = Decimal(result["original_price"]) if result.get("original_price") else Decimal("0")

    return NegotiationResponse(
        negotiation_id=result["negotiation_id"],
        status=result["status"],
        product_id=request.product_id,
        original_price=original_price,
        buyer_price=request.buyer_price,
        counter_price=counter_price,
        discount_percent=discount_percent,
        margin_percent=margin_percent,
        reason=result["reason"],
        message=message,
        checks=result.get("checks", []),
        violations=result.get("violations", [])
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


@router.post(
    "/{negotiation_id}/respond",
    response_model=NegotiationResponse
)
def respond_to_negotiation(
    negotiation_id: str,
    request: NegotiationRequest,
    db: Session = Depends(get_db)
):
    # 1. Find existing negotiation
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

    # 2. Do not allow responses to completed negotiations
    if negotiation.status in ["ACCEPTED", "REJECTED"]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )

    # 3. Use the product associated with this negotiation in DB as the source of truth
    product_id = negotiation.product_id

    # 4. Record buyer's response
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="BUYER_DECISION",
            actor="BUYER_AGENT",
            payload={
                "buyer_price": str(request.buyer_price),
                "quantity": request.quantity,
                "message": request.message
            }
        )
    )

    db.commit()

    # 5. Run the SAME deterministic negotiation engine
    result = evaluate_negotiation(
        db=db,
        product_id=product_id,
        buyer_price=request.buyer_price,
        quantity=request.quantity,
        negotiation_id=negotiation_id
    )


    if result["status"] == "ERROR":

        status_code = 404

        if result["message"] == "Insufficient inventory":
            status_code = 409

        raise HTTPException(
            status_code=status_code,
            detail=result["message"]
        )

    # 6. Prepare context for LLM
    llm_context = {
        "decision": result["status"],
        "buyer_price": str(request.buyer_price),
        "counter_price": (
            str(result["counter_price"])
            if result.get("counter_price")
            else None
        ),
        "reason": result["reason"],
        "violations": result.get("violations", []),
        "discount_percent": (
            str(result["discount_percent"])
            if result.get("discount_percent")
            else None
        ),
        "margin_percent": (
            str(result["margin_percent"])
            if result.get("margin_percent")
            else None
        )
    }

    # 7. LLM only generates conversational explanation
    buyer_msg_text = (
        f"The buyer offered ₹{request.buyer_price}. Message: '{request.message}'"
        if request.message
        else f"The buyer offered ₹{request.buyer_price}."
    )
    message = generate_negotiation_message(
        buyer_message=buyer_msg_text,
        policy_output=llm_context
    )


    # 8. Convert values for Pydantic response
    counter_price = (
        Decimal(result["counter_price"])
        if result.get("counter_price")
        else None
    )

    discount_percent = (
        Decimal(result["discount_percent"])
        if result.get("discount_percent")
        else None
    )

    margin_percent = (
        Decimal(result["margin_percent"])
        if result.get("margin_percent")
        else None
    )

    original_price = (
        Decimal(result["original_price"])
        if result.get("original_price")
        else Decimal("0")
    )

    return NegotiationResponse(
        negotiation_id=result["negotiation_id"],
        status=result["status"],
        product_id=request.product_id,
        original_price=original_price,
        buyer_price=request.buyer_price,
        counter_price=counter_price,
        discount_percent=discount_percent,
        margin_percent=margin_percent,
        reason=result["reason"],
        message=message,
        checks=result.get("checks", []),
        violations=result.get("violations", [])
    )


@router.post(
    "/{negotiation_id}/reject"
)
def reject_negotiation(
    negotiation_id: str,
    db: Session = Depends(get_db)
):
    # 1. Find existing negotiation
    negotiation = (
        db.query(Negotiation)
        .filter(Negotiation.id == negotiation_id)
        .first()
    )

    if not negotiation:
        raise HTTPException(
            status_code=404,
            detail="Negotiation not found"
        )

    # 2. Make sure it isn't already completed
    if negotiation.status in ["ACCEPTED", "REJECTED"]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )

    # 3. Mark as REJECTED
    negotiation.status = "REJECTED"

    # 4. Record audit event
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="BUYER_DECISION",
            actor="BUYER_AGENT",
            payload={
                "decision": "REJECT"
            }
        )
    )

    db.commit()

    return {
        "status": "REJECTED",
        "negotiation_id": negotiation.id
    }

