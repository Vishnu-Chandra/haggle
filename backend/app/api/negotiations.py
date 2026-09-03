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
    NegotiationResponse,
    ChatRequest,
    ChatResponse,
    NegotiationStartRequest,
    NegotiationStartResponse
)

from app.services.conversation_service import (
    generate_negotiation_message,
    extract_buyer_intent
)

from app.services.negotiation_engine import (
    evaluate_negotiation
)

from app.services.bundle_engine import (
    evaluate_bundle
)

from app.services.negotiation_service import (
    calculate_minimum_allowed_price
)

from app.services.product_resolver import (
    resolve_product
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
        "quantity": result.get("quantity", request.quantity),
        "original_total": result.get("original_total"),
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
        original_total=(
            Decimal(result["original_total"])
            if result.get("original_total")
            else None
        ),
        buyer_price=request.buyer_price,
        quantity=result.get("quantity", request.quantity),
        counter_price=counter_price,
        discount_percent=discount_percent,
        margin_percent=margin_percent,
        reason=result["reason"],
        message=message,
        checks=result.get("checks", []),
        violations=result.get("violations", [])
    )


@router.post(
    "/start",
    response_model=NegotiationStartResponse
)
def start_negotiation(
    request: NegotiationStartRequest,
    db: Session = Depends(get_db)
):
    # ---------------------------------------------------------
    # 1. Find product
    # ---------------------------------------------------------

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

    # ---------------------------------------------------------
    # 2. Check inventory
    # ---------------------------------------------------------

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
        inventory.quantity -
        inventory.reserved_quantity
    )

    if request.quantity > available_quantity:
        raise HTTPException(
            status_code=409,
            detail="Insufficient inventory"
        )

    # ---------------------------------------------------------
    # 3. Check merchant policy
    # ---------------------------------------------------------

    policy = (
        db.query(MerchantPolicy)
        .filter(
            MerchantPolicy.merchant_id ==
            product.merchant_id
        )
        .first()
    )

    if not policy:
        raise HTTPException(
            status_code=404,
            detail="Merchant policy not configured"
        )

    if not policy.negotiation_enabled:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is disabled for this merchant"
        )

    # ---------------------------------------------------------
    # 4. Create negotiation session
    # ---------------------------------------------------------

    negotiation = Negotiation(
        merchant_id=product.merchant_id,
        product_id=product.id,
        buyer_session_id="demo-buyer",
        status="ACTIVE"
    )

    db.add(negotiation)
    db.flush()

    # ---------------------------------------------------------
    # 5. Audit event
    # ---------------------------------------------------------

    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="NEGOTIATION_STARTED",
            actor="BUYER_AGENT",
            payload={
                "product_id": product.id,
                "quantity": request.quantity,
                "available_quantity": available_quantity
            }
        )
    )

    db.commit()
    db.refresh(negotiation)

    # ---------------------------------------------------------
    # 6. Return session
    # ---------------------------------------------------------

    return NegotiationStartResponse(
        negotiation_id=negotiation.id,
        product_id=product.id,
        quantity=request.quantity,
        status=negotiation.status,
        message=(
            f"Negotiation started for {product.name}."
        )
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

    # 2. Do not allow responses to completed or cancelled negotiations
    if negotiation.status in ["ACCEPTED", "REJECTED", "CANCELLED"]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )

    # 3. Check if this is an acceptance of an active bundle offer
    pricing_events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.negotiation_id == negotiation.id,
            AuditEvent.event_type.in_([
                "BUNDLE_OFFER_GENERATED",
                "COUNTER_OFFER_GENERATED",
                "POLICY_EVALUATION"
            ])
        )
        .order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc())
        .all()
    )

    latest_pricing_event = pricing_events[-1] if pricing_events else None
    bundle_events = [e for e in pricing_events if e.event_type == "BUNDLE_OFFER_GENERATED"]
    latest_bundle_event = bundle_events[-1] if bundle_events else None

    if latest_bundle_event and latest_bundle_event.payload:
        b_payload = latest_bundle_event.payload
        expected_bundle_price = Decimal(str(b_payload.get("bundle_price"))).quantize(Decimal("0.01"))
        
        # Check if the buyer's response price matches the bundle offer price
        if request.buyer_price.quantize(Decimal("0.01")) == expected_bundle_price:
            if latest_pricing_event and latest_pricing_event.id != latest_bundle_event.id:
                raise HTTPException(
                    status_code=409,
                    detail="This bundle offer has expired or was replaced by a newer offer."
                )


            # Accept the bundle offer
            negotiation.status = "ACCEPTED"

            offer = Offer(
                negotiation_id=negotiation.id,
                original_price=Decimal(str(b_payload.get("original_total", expected_bundle_price))),
                buyer_price=expected_bundle_price,
                offered_price=expected_bundle_price,
                discount_percent=Decimal(str(b_payload.get("discount_percent", 0))),
                margin_percent=Decimal(str(b_payload.get("margin_percent", 0))),
                status="ACCEPTED",
                reason="bundle_offer_accepted"
            )
            db.add(offer)

            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="OFFER_ACCEPTED",
                    actor="POLICY_ENGINE",
                    payload=sanitize_payload({
                        "bundle_price": str(expected_bundle_price),
                        "products": b_payload.get("products", []),
                        "original_total": str(b_payload.get("original_total")),
                        "discount_percent": str(b_payload.get("discount_percent")),
                        "is_bundle": True
                    })
                )
            )

            db.commit()

            message = f"Deal accepted! Your bundle total is ₹{expected_bundle_price}."
            orig_tot = Decimal(str(b_payload.get("original_total", expected_bundle_price)))
            disc_pct = Decimal(str(b_payload.get("discount_percent", 0)))
            marg_pct = Decimal(str(b_payload.get("margin_percent", 0)))
            resp_qty = request.quantity or 1
            bundle_unit_price = (expected_bundle_price / Decimal(str(resp_qty))).quantize(Decimal("0.01"))

            return NegotiationResponse(
                negotiation_id=negotiation.id,
                status="ACCEPT",
                product_id=negotiation.product_id,
                original_price=orig_tot,
                original_total=orig_tot,
                buyer_price=expected_bundle_price,
                quantity=resp_qty,
                unit_price=bundle_unit_price,
                total_amount=expected_bundle_price,
                counter_price=None,
                discount_percent=disc_pct,
                margin_percent=marg_pct,
                reason="bundle_offer_accepted",
                message=message,
                checks=[],
                violations=[]
            )


    # 4. Use the product associated with this negotiation in DB as the source of truth
    product_id = negotiation.product_id

    # 5. Record buyer's response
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

    # 6. Run the SAME deterministic negotiation engine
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

    # 7. Prepare context for LLM
    llm_context = {
        "decision": result["status"],
        "quantity": result.get("quantity", request.quantity),
        "original_total": result.get("original_total"),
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

    # 8. LLM only generates conversational explanation
    buyer_msg_text = (
        f"The buyer offered ₹{request.buyer_price}. Message: '{request.message}'"
        if request.message
        else f"The buyer offered ₹{request.buyer_price}."
    )
    message = generate_negotiation_message(
        buyer_message=buyer_msg_text,
        policy_output=llm_context
    )

    # 9. Convert values for Pydantic response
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

    resp_qty = result.get("quantity", request.quantity) or 1
    unit_price = (
        (Decimal(str(request.buyer_price)) / Decimal(str(resp_qty))).quantize(Decimal("0.01"))
        if result["status"] == "ACCEPT"
        else None
    )
    total_amount = (
        Decimal(str(request.buyer_price)).quantize(Decimal("0.01"))
        if result["status"] == "ACCEPT"
        else None
    )


    return NegotiationResponse(
        negotiation_id=result["negotiation_id"],
        status=result["status"],
        product_id=request.product_id,
        original_price=original_price,
        original_total=(
            Decimal(result["original_total"])
            if result.get("original_total")
            else None
        ),
        buyer_price=request.buyer_price,
        quantity=resp_qty,
        unit_price=unit_price,
        total_amount=total_amount,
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

    # 2. Make sure it isn't already completed or cancelled
    if negotiation.status in ["ACCEPTED", "REJECTED", "CANCELLED"]:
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


@router.post(
    "/{negotiation_id}/cancel"
)
def cancel_negotiation(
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

    # 2. Idempotent cancellation: if already cancelled, return 200 with status CANCELLED
    if negotiation.status == "CANCELLED":
        return {
            "status": "CANCELLED",
            "negotiation_id": negotiation.id
        }

    # 3. If already completed (ACCEPTED) or REJECTED, return 409
    if negotiation.status in ["ACCEPTED", "REJECTED"]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )

    # 4. Mark as CANCELLED
    negotiation.status = "CANCELLED"

    # 5. Record audit event
    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="NEGOTIATION_CANCELLED",
            actor="BUYER_AGENT",
            payload={
                "reason": "buyer_cancelled"
            }
        )
    )

    db.commit()

    return {
        "status": "CANCELLED",
        "negotiation_id": negotiation.id
    }



@router.post(
    "/{negotiation_id}/chat",
    response_model=ChatResponse
)
def chat_with_merchant(
    negotiation_id: str,
    request: ChatRequest,
    db: Session = Depends(get_db)
):
    # ---------------------------------------------------------
    # 1. Find negotiation
    # ---------------------------------------------------------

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

    # ---------------------------------------------------------
    # 2. Don't allow chat after completion
    # ---------------------------------------------------------

    if negotiation.status in [
        "ACCEPTED",
        "REJECTED",
        "CANCELLED"
    ]:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is already completed"
        )


    # ---------------------------------------------------------
    # 3. Retrieve conversation history
    # ---------------------------------------------------------

    previous_events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.negotiation_id == negotiation.id,
            AuditEvent.event_type.in_([
                "CHAT_MESSAGE",
                "CHAT_RESPONSE"
            ])
        )
        .order_by(
            AuditEvent.created_at.asc()
        )
        .all()
    )

    conversation_history = []

    for event in previous_events:
        conversation_history.append({
            "actor": event.actor,
            "message": event.payload.get("message", "")
        })

    # ---------------------------------------------------------
    # 4. Extract intent using LLM
    # ---------------------------------------------------------

    intent_data = extract_buyer_intent(
        buyer_message=request.message,
        conversation_history=conversation_history
    )

    intent = intent_data.get(
        "intent",
        "OTHER"
    )

    buyer_price = intent_data.get(
        "buyer_price"
    )

    product_name = intent_data.get(
        "product_name"
    )

    extracted_quantity = intent_data.get("quantity")
    try:
        quantity = (
            int(extracted_quantity)
            if extracted_quantity is not None
            else None
        )
    except (TypeError, ValueError):
        quantity = 0

    # ---------------------------------------------------------
    # Determine effective quantity across turns
    # ---------------------------------------------------------
    effective_quantity = None
    if quantity is not None:
        effective_quantity = quantity
    else:
        turn_events = (
            db.query(AuditEvent)
            .filter(
                AuditEvent.negotiation_id == negotiation.id,
                AuditEvent.event_type.in_([
                    "CHAT_MESSAGE",
                    "INVENTORY_CHECK",
                    "POLICY_EVALUATION",
                    "COUNTER_OFFER_GENERATED",
                    "OFFER_ACCEPTED",
                    "BUYER_DECISION"
                ])
            )
            .all()
        )
        for ev in reversed(turn_events):
            payload = ev.payload or {}
            if isinstance(payload, dict):
                qty_val = payload.get("quantity") or payload.get("requested_quantity")
                if qty_val is not None:
                    try:
                        parsed_qty = int(qty_val)
                        if parsed_qty > 0:
                            effective_quantity = parsed_qty
                            break
                    except (ValueError, TypeError):
                        pass

        if effective_quantity is None:
            start_event = (
                db.query(AuditEvent)
                .filter(
                    AuditEvent.negotiation_id == negotiation.id,
                    AuditEvent.event_type == "NEGOTIATION_STARTED"
                )
                .first()
            )
            if start_event and isinstance(start_event.payload, dict):
                qty_val = start_event.payload.get("quantity")
                if qty_val is not None:
                    try:
                        effective_quantity = int(qty_val)
                    except (ValueError, TypeError):
                        pass

        if effective_quantity is None or effective_quantity <= 0:
            effective_quantity = 1

    # ---------------------------------------------------------
    # 4. Record buyer message
    # ---------------------------------------------------------

    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="CHAT_MESSAGE",
            actor="BUYER",
            payload={
                "message": request.message,
                "intent": intent,
                "buyer_price": buyer_price,
                "quantity": quantity
            }
        )
    )

    db.commit()

    if quantity is not None and quantity <= 0:
        merchant_message = "Please provide a quantity greater than zero."
        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="CHAT_RESPONSE",
                actor="MERCHANT_AGENT",
                payload={"intent": intent, "message": merchant_message}
            )
        )
        db.commit()
        return ChatResponse(
            negotiation_id=negotiation.id,
            intent=intent,
            message=merchant_message,
            status="REJECT",
            quantity=quantity
        )

    # ---------------------------------------------------------
    # 4b. PRICE INQUIRY / "DO THAT" / "WHAT IS THE PRICE FOR IT?"
    # ---------------------------------------------------------
    lower_msg = request.message.strip().lower()
    inquiry_phrases = [
        "do that", "yes", "okay", "go ahead", "check it",
        "what is the price", "what's the price", "what is the price for it",
        "how much", "what can you offer", "what's your best price",
        "what is your best price", "how much for those",
        "can you give me your best price", "best price",
        "can you do better", "give me a better price",
        "give me a discount", "give me discount"
    ]
    is_price_inquiry = (
        intent == "PRICE_INQUIRY" or
        (buyer_price is None and any(phrase in lower_msg for phrase in inquiry_phrases))
    )

    if is_price_inquiry and buyer_price is None:
        product = (
            db.query(Product)
            .filter(Product.id == negotiation.product_id)
            .first()
        )
        policy = (
            db.query(MerchantPolicy)
            .filter(MerchantPolicy.merchant_id == negotiation.merchant_id)
            .first()
        )

        if not product or not policy:
            raise HTTPException(status_code=404, detail="Product or policy not found")

        # Inventory check
        inventory = (
            db.query(Inventory)
            .filter(Inventory.product_id == product.id)
            .first()
        )
        available_quantity = (
            inventory.quantity - inventory.reserved_quantity
            if inventory
            else 0
        )

        if effective_quantity > available_quantity:
            merchant_message = f"You requested {effective_quantity} units, but only {available_quantity} are currently available."
            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="INVENTORY_CHECK",
                    actor="SYSTEM",
                    payload={
                        "requested_quantity": effective_quantity,
                        "available_quantity": available_quantity,
                        "passed": False
                    }
                )
            )
            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="CHAT_RESPONSE",
                    actor="MERCHANT_AGENT",
                    payload={"intent": intent, "message": merchant_message}
                )
            )
            db.commit()
            return ChatResponse(
                negotiation_id=negotiation.id,
                intent=intent,
                message=merchant_message,
                status="REJECT",
                quantity=effective_quantity
            )

        calc_result = calculate_minimum_allowed_price(
            product=product,
            policy=policy,
            quantity=effective_quantity
        )

        if calc_result["status"] == "REJECT":
            merchant_message = calc_result.get("message", "The requested quantity exceeds policy limits.")
            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="CHAT_RESPONSE",
                    actor="MERCHANT_AGENT",
                    payload={"intent": intent, "message": merchant_message}
                )
            )
            db.commit()
            return ChatResponse(
                negotiation_id=negotiation.id,
                intent=intent,
                message=merchant_message,
                status="REJECT",
                quantity=effective_quantity
            )

        counter_price = calc_result["counter_price"]
        original_total = calc_result["original_total"]
        discount_percent = calc_result["discount_percent"]
        margin_percent = calc_result["margin_percent"]

        negotiation.status = "COUNTERED"

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="COUNTER_OFFER_GENERATED",
                actor="NEGOTIATION_ENGINE",
                payload=sanitize_payload({
                    "counter_price": str(counter_price),
                    "quantity": effective_quantity,
                    "original_total": str(original_total),
                    "discount_percent": str(discount_percent),
                    "margin_percent": str(margin_percent),
                    "inquiry": True
                })
            )
        )

        llm_context = {
            "decision": "COUNTER",
            "product_name": product.name,
            "quantity": effective_quantity,
            "original_total": str(original_total),
            "counter_price": str(counter_price),
            "discount_percent": str(discount_percent),
            "margin_percent": str(margin_percent)
        }

        merchant_message = generate_negotiation_message(
            buyer_message=request.message,
            policy_output=llm_context
        )

        db.add(
            AuditEvent(
                negotiation_id=negotiation.id,
                event_type="CHAT_RESPONSE",
                actor="MERCHANT_AGENT",
                payload={
                    "intent": intent,
                    "message": merchant_message
                }
            )
        )

        db.commit()

        return ChatResponse(
            negotiation_id=negotiation.id,
            intent=intent,
            message=merchant_message,
            status="COUNTER",
            quantity=effective_quantity,
            original_total=original_total,
            buyer_price=None,
            counter_price=counter_price,
            discount_percent=discount_percent
        )

    # ---------------------------------------------------------
    # 5. PRICE OFFER
    # ---------------------------------------------------------

    if intent == "PRICE_OFFER" and buyer_price is not None:


        result = evaluate_negotiation(
            db=db,
            product_id=negotiation.product_id,
            buyer_price=Decimal(str(buyer_price)),
            quantity=effective_quantity,
            negotiation_id=negotiation.id
        )

        if result["status"] == "ERROR":
            raise HTTPException(
                status_code=404,
                detail=result["message"]
            )

        llm_context = {
            "decision": result["status"],
            "quantity": result.get("quantity"),
            "original_total": result.get("original_total"),
            "buyer_price": str(
                result["buyer_price"]
            ),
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

        merchant_message = generate_negotiation_message(
            buyer_message=request.message,
            policy_output=llm_context
        )

        resp_qty = result.get("quantity") or 1
        b_price = (
            Decimal(str(result["buyer_price"]))
            if result.get("buyer_price")
            else None
        )
        unit_price = (
            (b_price / Decimal(str(resp_qty))).quantize(Decimal("0.01"))
            if (result["status"] == "ACCEPT" and b_price is not None)
            else None
        )
        total_amount = b_price if result["status"] == "ACCEPT" else None

        return ChatResponse(
            negotiation_id=negotiation.id,
            intent=intent,
            message=merchant_message,
            status=result["status"],
            quantity=result.get("quantity"),
            unit_price=unit_price,
            total_amount=total_amount,
            original_total=(
                Decimal(str(result["original_total"]))
                if result.get("original_total")
                else None
            ),
            buyer_price=b_price,
            counter_price=(
                Decimal(str(result["counter_price"]))
                if result.get("counter_price")
                else None
            )
        )


    # ---------------------------------------------------------
    # 6. NON-PRICE CONVERSATION
    # ---------------------------------------------------------

    if intent == "BUNDLE_REQUEST":

        requested_product_name = intent_data.get(
            "product_name"
        )

        bundle_quantity = intent_data.get(
            "quantity", 1
        ) or 1

        if not requested_product_name:

            merchant_message = (
                "Sure! Which other product would "
                "you like to add to the bundle?"
            )

        else:

            # -----------------------------------------------
            # BUNDLE: Product lookup using Hybrid Product Resolver
            # -----------------------------------------------
            candidate_products = (
                db.query(Product)
                .filter(
                    Product.merchant_id == negotiation.merchant_id,
                    Product.active == True,
                    Product.id != negotiation.product_id
                )
                .all()
            )

            all_catalog_products = (
                db.query(Product)
                .filter(Product.active == True)
                .all()
            )

            resolution = resolve_product(
                query=requested_product_name,
                candidate_products=candidate_products,
                all_catalog_products=all_catalog_products
            )

            resolution_payload = {
                "query": requested_product_name,
                "status": resolution.status,
            }
            if resolution.product:
                resolution_payload["resolved_product_id"] = resolution.product.id
                resolution_payload["resolved_product_name"] = resolution.product.name
                resolution_payload["method"] = resolution.method
                if resolution.confidence is not None:
                    resolution_payload["confidence"] = resolution.confidence

            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="PRODUCT_RESOLUTION",
                    actor="PRODUCT_RESOLVER",
                    payload=sanitize_payload(resolution_payload)
                )
            )

            if resolution.status != "RESOLVED":
                merchant_message = resolution.message
            else:
                bundle_product = resolution.product


                # -------------------------------------------
                # BUNDLE: Inventory check
                # -------------------------------------------

                bundle_inv = (
                    db.query(Inventory)
                    .filter(
                        Inventory.product_id ==
                        bundle_product.id
                    )
                    .first()
                )

                if not bundle_inv:
                    merchant_message = (
                        f"{bundle_product.name} is "
                        f"currently not available "
                        f"for bundling."
                    )

                elif (
                    bundle_inv.quantity -
                    bundle_inv.reserved_quantity
                ) < bundle_quantity:
                    merchant_message = (
                        f"{bundle_product.name} is "
                        f"currently out of stock."
                    )

                else:

                    # ---------------------------------------
                    # BUNDLE: Get primary product
                    # ---------------------------------------

                    primary_product = (
                        db.query(Product)
                        .filter(
                            Product.id ==
                            negotiation.product_id
                        )
                        .first()
                    )

                    # ---------------------------------------
                    # BUNDLE: Get merchant policy
                    # ---------------------------------------

                    policy = (
                        db.query(MerchantPolicy)
                        .filter(
                            MerchantPolicy.merchant_id ==
                            negotiation.merchant_id
                        )
                        .first()
                    )

                    if not policy:
                        merchant_message = (
                            "Merchant policy is not "
                            "configured for bundles."
                        )
                    else:

                        # -----------------------------------
                        # BUNDLE: Deterministic engine
                        # -----------------------------------

                        bundle_result = evaluate_bundle(
                            primary_product=primary_product,
                            bundle_product=bundle_product,
                            policy=policy,
                            primary_quantity=1,
                            bundle_quantity=bundle_quantity
                        )

                        # -----------------------------------
                        # BUNDLE: Audit — policy evaluation
                        # -----------------------------------

                        db.add(
                            AuditEvent(
                                negotiation_id=negotiation.id,
                                event_type="BUNDLE_POLICY_EVALUATION",
                                actor="POLICY_ENGINE",
                                payload=sanitize_payload({
                                    "primary_product_id": primary_product.id,
                                    "bundle_product_id": bundle_product.id,
                                    "status": bundle_result["status"],
                                    "reason": bundle_result["reason"],
                                    "original_total": bundle_result.get("original_total"),
                                    "bundle_price": bundle_result.get("bundle_price"),
                                    "discount_percent": bundle_result.get("discount_percent"),
                                    "margin_percent": bundle_result.get("margin_percent"),
                                    "checks": bundle_result.get("checks", []),
                                    "violations": bundle_result.get("violations", [])
                                })
                            )
                        )

                        llm_context = {
                            "decision": bundle_result["status"],
                            "reason": bundle_result["reason"],
                            "primary_product": primary_product.name,
                            "bundle_product": bundle_product.name,
                            "original_total": bundle_result.get("original_total"),
                            "bundle_price": bundle_result.get("bundle_price"),
                            "savings": bundle_result.get("savings"),
                            "discount_percent": bundle_result.get("discount_percent"),
                            "margin_percent": bundle_result.get("margin_percent"),
                            "violations": bundle_result.get("violations", [])
                        }

                        merchant_message = generate_negotiation_message(
                            buyer_message=request.message,
                            policy_output=llm_context
                        )

                        if bundle_result["status"] == "ACCEPT":

                            # --------------------------------
                            # BUNDLE: Mark negotiation as COUNTERED (offer presented, not accepted)
                            # --------------------------------
                            negotiation.status = "COUNTERED"

                            db.add(
                                AuditEvent(
                                    negotiation_id=negotiation.id,
                                    event_type="BUNDLE_OFFER_GENERATED",
                                    actor="NEGOTIATION_ENGINE",
                                    payload=sanitize_payload({
                                        "products": bundle_result["products"],
                                        "original_total": bundle_result["original_total"],
                                        "bundle_price": bundle_result["bundle_price"],
                                        "savings": bundle_result["savings"],
                                        "discount_percent": bundle_result["discount_percent"],
                                        "margin_percent": bundle_result["margin_percent"]
                                    })
                                )
                            )

                        db.add(
                            AuditEvent(
                                negotiation_id=negotiation.id,
                                event_type="CHAT_RESPONSE",
                                actor="MERCHANT_AGENT",
                                payload={
                                    "intent": intent,
                                    "message": merchant_message
                                }
                            )
                        )

                        db.commit()

                        bundle_price_val = bundle_result.get("bundle_price")
                        savings_val = bundle_result.get("savings")
                        discount_pct = bundle_result.get("discount_percent")

                        # Return BUNDLE_OFFER status — never auto-accept
                        # Buyer must explicitly call /respond to accept
                        response_status = (
                            "BUNDLE_OFFER"
                            if bundle_result["status"] == "ACCEPT"
                            else "REJECT"
                        )
                        return ChatResponse(
                            negotiation_id=negotiation.id,
                            intent=intent,
                            message=merchant_message,
                            status=response_status,
                            buyer_price=None,
                            counter_price=(
                                Decimal(str(bundle_price_val))
                                if bundle_price_val is not None
                                else None
                            ),
                            bundle_price=(
                                Decimal(str(bundle_price_val))
                                if bundle_price_val is not None
                                else None
                            ),
                            savings=(
                                Decimal(str(savings_val))
                                if savings_val is not None
                                else None
                            ),
                            discount_percent=(
                                Decimal(str(discount_pct))
                                if discount_pct is not None
                                else None
                            ),
                            bundle_products=bundle_result.get("products")
                        )

    elif intent == "QUANTITY_REQUEST":

        if quantity is None:
            merchant_message = "How many units would you like to purchase?"
        else:
            inventory = (
                db.query(Inventory)
                .filter(Inventory.product_id == negotiation.product_id)
                .first()
            )
            available_quantity = (
                inventory.quantity - inventory.reserved_quantity
                if inventory
                else 0
            )
            passed = inventory is not None and quantity <= available_quantity

            db.add(
                AuditEvent(
                    negotiation_id=negotiation.id,
                    event_type="INVENTORY_CHECK",
                    actor="SYSTEM",
                    payload={
                        "requested_quantity": quantity,
                        "available_quantity": available_quantity,
                        "passed": passed
                    }
                )
            )

            if not passed:
                merchant_message = (
                    f"You requested {quantity} units, but only "
                    f"{available_quantity} are currently available."
                )
                db.add(
                    AuditEvent(
                        negotiation_id=negotiation.id,
                        event_type="CHAT_RESPONSE",
                        actor="MERCHANT_AGENT",
                        payload={"intent": intent, "message": merchant_message}
                    )
                )
                db.commit()
                return ChatResponse(
                    negotiation_id=negotiation.id,
                    intent=intent,
                    message=merchant_message,
                    status="REJECT",
                    quantity=quantity
                )

            merchant_message = (
                f"Sure. I can check pricing for {quantity} "
                f"unit{'s' if quantity != 1 else ''}."
            )

    elif intent == "PRODUCT_QUESTION":

        merchant_message = (
            "I'd be happy to help with the product. "
            "What would you like to know?"
        )

    elif intent == "ACCEPT_COUNTER":

        merchant_message = (
            "Please confirm the counter price you "
            "would like to accept."
        )

    elif intent == "REJECT_COUNTER":

        merchant_message = (
            "No problem. We can end the negotiation "
            "here if you'd like."
        )

    else:

        merchant_message = (
            "Absolutely. I'm happy to help you "
            "find a suitable deal. What would "
            "you like to negotiate?"
        )

    # ---------------------------------------------------------
    # 7. Record merchant response
    # ---------------------------------------------------------

    db.add(
        AuditEvent(
            negotiation_id=negotiation.id,
            event_type="CHAT_RESPONSE",
            actor="MERCHANT_AGENT",
            payload={
                "intent": intent,
                "message": merchant_message
            }
        )
    )

    db.commit()

    return ChatResponse(
        negotiation_id=negotiation.id,
        intent=intent,
        message=merchant_message,
        status="CONVERSATION",
        quantity=quantity,
        buyer_price=None,
        counter_price=None
    )
