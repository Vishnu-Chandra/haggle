from app.api.catalog import router
from app.db.database import get_db
from fastapi import Depends
from app.schemas.negotiation import NegotiationRequest
from app.schemas.negotiation import NegotiationResponse
from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent
from app.models.product import Product

from app.services.negotiation_service import (
    validate_offer,
    generate_counter_offer,
    money
)


def sanitize_payload(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: sanitize_payload(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_payload(i) for i in obj]
    return obj


def format_decimal(val) -> str | None:
    if val is None:
        return None
    if isinstance(val, Decimal):
        return f"{val:.2f}"
    return str(val)


def evaluate_negotiation(
    db: Session,
    product_id: str,
    buyer_price: Decimal,
    quantity: int,
    negotiation_id: str = None
) -> dict:
    # 1. Find product
    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.active == True
        )
        .first()
    )

    if not product:
        return {
            "status": "ERROR",
            "message": "Product not found"
        }

    if quantity <= 0:
        return {
            "status": "REJECT",
            "reason": "invalid_quantity",
            "message": "Please provide a quantity greater than zero.",
            "quantity": quantity,
        }

    # 2. Check inventory
    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.product_id == product.id
        )
        .first()
    )

    if not inventory:
        return {
            "status": "ERROR",
            "message": "Inventory not found"
        }

    available_quantity = (
        inventory.quantity - inventory.reserved_quantity
    )

    # 3. Create or fetch negotiation session before auditing inventory.
    if negotiation_id:
        negotiation = (
            db.query(Negotiation)
            .filter(
                Negotiation.id == negotiation_id
            )
            .first()
        )
        if not negotiation:
            return {
                "status": "ERROR",
                "message": "Negotiation not found"
            }
        if negotiation.status in [
            "ACCEPTED",
            "REJECTED"
        ]:
            return {
                "status": "ERROR",
                "message": "Negotiation is already completed"
            }

    else:
        negotiation = Negotiation(
            merchant_id=product.merchant_id,
            product_id=product.id,
            buyer_session_id="demo-buyer",
            status="ACTIVE"
        )
        db.add(negotiation)
        db.flush()

        # Audit — NEGOTIATION STARTED
        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="NEGOTIATION_STARTED",
                actor="BUYER_AGENT",
                payload={
                    "product_id": product.id,
                    "quantity": quantity,
                    "buyer_price": str(buyer_price)
                }
            )
        )

    # Audit — INVENTORY CHECK
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="INVENTORY_CHECK",
            actor="SYSTEM",
            payload={
                "requested_quantity": quantity,
                "available_quantity": available_quantity,
                "passed": quantity <= available_quantity
            }
        )
    )

    original_price = money(Decimal(str(product.price)))
    original_total = money(original_price * quantity)
    cost_total = money(Decimal(str(product.cost_price)) * quantity)

    if quantity > available_quantity:
        db.commit()
        return {
            "negotiation_id": negotiation.id,
            "status": "REJECT",
            "product_name": product.name,
            "quantity": quantity,
            "original_price": format_decimal(original_price),
            "original_total": format_decimal(original_total),
            "buyer_price": format_decimal(buyer_price),
            "counter_price": None,
            "discount_percent": None,
            "margin_percent": None,
            "reason": "insufficient_inventory",
            "message": f"We only have {available_quantity} units available.",
            "checks": [],
            "violations": [{
                "rule": "inventory",
                "requested_quantity": quantity,
                "available_quantity": available_quantity,
                "message": "Insufficient inventory"
            }]
        }

    # 4. Get merchant policy
    policy = (
        db.query(MerchantPolicy)
        .filter(
            MerchantPolicy.merchant_id == product.merchant_id
        )
        .first()
    )

    if not policy:
        return {
            "status": "ERROR",
            "message": "Merchant policy not configured"
        }

    # 5. Check if negotiation is enabled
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

        return {
            "negotiation_id": negotiation.id,
            "status": "REJECT",
            "quantity": quantity,
            "original_price": format_decimal(original_price),
            "original_total": format_decimal(original_total),
            "buyer_price": format_decimal(buyer_price),
            "counter_price": None,
            "discount_percent": None,
            "margin_percent": None,
            "reason": "negotiation_disabled",
            "checks": [],
            "violations": []
        }

    # 6. Validate buyer offer
    validation = validate_offer(
        original_price=original_total,
        cost_price=cost_total,
        offered_price=buyer_price,
        max_discount_percent=policy.max_discount_percent,
        min_margin_percent=policy.min_margin_percent,
        max_order_value=policy.max_order_value
    )

    # Audit — POLICY EVALUATION
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="POLICY_EVALUATION",
            actor="POLICY_ENGINE",
            payload=sanitize_payload({
                "checks": validation["checks"],
                "violations": validation["violations"],
                "quantity": quantity,
                "original_total": str(original_total),
                "buyer_total": str(buyer_price),
                "discount_percent": str(validation["discount_percent"]),
                "margin_percent": str(validation["margin_percent"])
            })
        )
    )

    # 7. ACCEPT
    if validation["status"] == "ACCEPT":
        negotiation.status = "ACCEPTED"

        offer = Offer(
            negotiation_id=negotiation.id,
            original_price=original_total,
            buyer_price=buyer_price,
            offered_price=buyer_price,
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
                    "price": str(buyer_price),
                    "quantity": quantity,
                    "original_total": str(original_total)
                }
            )
        )
        db.commit()

        return {
            "negotiation_id": negotiation.id,
            "status": "ACCEPT",
            "product_name": product.name,
            "quantity": quantity,
            "original_price": format_decimal(original_price),
            "original_total": format_decimal(original_total),
            "buyer_price": format_decimal(buyer_price),
            "counter_price": None,
            "discount_percent": format_decimal(validation["discount_percent"]),
            "margin_percent": format_decimal(validation["margin_percent"]),
            "reason": validation["reason"],
            "checks": validation["checks"],
            "violations": validation["violations"]
        }

    # 8. COUNTER / REJECT (generate counter offer)
    counter = generate_counter_offer(
        original_price=original_total,
        cost_price=cost_total,
        buyer_price=buyer_price,
        max_discount_percent=policy.max_discount_percent,
        min_margin_percent=policy.min_margin_percent,
        max_order_value=policy.max_order_value
    )

    if counter["status"] == "COUNTER":
        negotiation.status = "COUNTERED"

        offer = Offer(
            negotiation_id=negotiation.id,
            original_price=original_total,
            buyer_price=buyer_price,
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
                    "buyer_price": str(buyer_price),
                    "counter_price": str(counter["counter_price"]),
                    "quantity": quantity,
                    "original_total": str(original_total),
                    "discount_percent": str(counter["discount_percent"]),
                    "margin_percent": str(counter["margin_percent"])
                }
            )
        )
    else:
        # REJECT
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

    db.commit()

    return {
        "negotiation_id": negotiation.id,
            "status": counter["status"],
            "product_name": product.name,
        "quantity": quantity,
        "original_price": format_decimal(original_price),
        "original_total": format_decimal(original_total),
        "buyer_price": format_decimal(buyer_price),
        "counter_price": format_decimal(counter.get("counter_price")),
        "discount_percent": format_decimal(counter.get("discount_percent")),
        "margin_percent": format_decimal(counter.get("margin_percent")),
        "reason": counter["reason"],
        "checks": validation["checks"],
        "violations": validation["violations"]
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

    # 2. Make sure negotiation can still continue
    if negotiation.status in [
        "ACCEPTED",
        "REJECTED"
    ]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )

    # 3. Make sure product belongs to this negotiation
    if str(negotiation.product_id) != str(request.product_id):
        raise HTTPException(
            status_code=400,
            detail="Product does not belong to this negotiation"
        )

    # 4. Record buyer's decision/response
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="BUYER_DECISION",
            actor="BUYER_AGENT",
            payload={
                "buyer_price": str(request.buyer_price),
                "quantity": request.quantity
            }
        )
    )

    db.commit()

    # 5. Run the SAME deterministic engine
    result = evaluate_negotiation(
        db=db,
        product_id=request.product_id,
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

    # 6. Build LLM context
    llm_context = {
        "decision": result["status"],
        "buyer_price": str(request.buyer_price),
        "counter_price": (
            str(result["counter_price"])
            if result.get("counter_price")
            else None
        ),
        "reason": result["reason"],
        "violations": result.get(
            "violations",
            []
        ),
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

    # 7. Generate conversational explanation
    message = generate_negotiation_message(
        buyer_message=(
            f"The buyer offered ₹{request.buyer_price}."
        ),
        policy_output=llm_context
    )

    # 8. Convert values for response schema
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
