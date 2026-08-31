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
        "REJECTED"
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
                "buyer_price": buyer_price
            }
        )
    )

    db.commit()

    # ---------------------------------------------------------
    # 5. PRICE OFFER
    # ---------------------------------------------------------

    if intent == "PRICE_OFFER" and buyer_price is not None:

        result = evaluate_negotiation(
            db=db,
            product_id=negotiation.product_id,
            buyer_price=Decimal(str(buyer_price)),
            quantity=1,
            negotiation_id=negotiation.id
        )

        if result["status"] == "ERROR":
            raise HTTPException(
                status_code=404,
                detail=result["message"]
            )

        llm_context = {
            "decision": result["status"],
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

        return ChatResponse(
            negotiation_id=negotiation.id,
            intent=intent,
            message=merchant_message,
            status=result["status"],
            buyer_price=(
                Decimal(str(result["buyer_price"]))
                if result.get("buyer_price")
                else None
            ),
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
            # BUNDLE: Product lookup
            # -----------------------------------------------

            bundle_product = (
                db.query(Product)
                .filter(
                    Product.active == True,
                    Product.name.ilike(
                        f"%{requested_product_name}%"
                    )
                )
                .first()
            )

            # Flexible keyword fallback if not found directly
            if not bundle_product and requested_product_name:
                words = [w.strip() for w in requested_product_name.split() if len(w.strip()) > 2]
                for word in words:
                    bundle_product = (
                        db.query(Product)
                        .filter(
                            Product.active == True,
                            (Product.name.ilike(f"%{word}%")) |
                            (Product.brand.ilike(f"%{word}%")) |
                            (Product.category.ilike(f"%{word}%"))
                        )
                        .first()
                    )
                    if bundle_product:
                        break

            if not bundle_product:

                merchant_message = (
                    f"I couldn't find a product matching "
                    f"'{requested_product_name}'. "
                    f"Could you clarify the product name?"
                )

            elif (
                bundle_product.merchant_id !=
                negotiation.merchant_id
            ):
                merchant_message = (
                    "That product isn't available from "
                    "this merchant, so I can't include "
                    "it in this bundle."
                )

            else:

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
                            # BUNDLE: Audit — offer generated
                            # --------------------------------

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

                        bundle_price = bundle_result.get("bundle_price")
                        return ChatResponse(
                            negotiation_id=negotiation.id,
                            intent=intent,
                            message=merchant_message,
                            status=bundle_result["status"],
                            buyer_price=(
                                Decimal(bundle_price)
                                if bundle_price is not None
                                else None
                            ),
                            counter_price=None,
                            bundle_price=(
                                Decimal(bundle_price)
                                if bundle_price is not None
                                else None
                            )
                        )

    elif intent == "QUANTITY_REQUEST":

        merchant_message = (
            "Sure. Tell me how many units you "
            "would like to purchase and I can "
            "check the available options."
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
        buyer_price=None,
        counter_price=None
    )
