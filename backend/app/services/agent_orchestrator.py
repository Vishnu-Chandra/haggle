from decimal import Decimal
from sqlalchemy.orm import Session

from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent

from app.services.negotiation_engine import (
    evaluate_negotiation,
)

from app.agents.buyer_agent import (
    evaluate_merchant_offer,
)

MAX_ROUNDS = 3


def run_negotiation(
    db: Session,
    product_id: str,
    buyer_budget: Decimal,
    initial_offer: Decimal,
    quantity: int = 1,
):
    buyer_offer = Decimal(initial_offer)
    history = []
    negotiation_id = None

    for round_number in range(1, MAX_ROUNDS + 1):
        # Call the unified negotiation engine
        result = evaluate_negotiation(
            db=db,
            product_id=product_id,
            buyer_price=buyer_offer,
            quantity=quantity,
            negotiation_id=negotiation_id
        )

        if result["status"] == "ERROR":
            return result

        # Store negotiation_id from the first turn
        negotiation_id = result["negotiation_id"]

        history.append({
            "round": round_number,
            "buyer_offer": str(buyer_offer),
            "merchant_decision": result["status"],
            "counter_price": result.get("counter_price")
        })

        # -------------------------------------------------
        # Merchant accepts
        # -------------------------------------------------
        if result["status"] == "ACCEPT":
            return {
                "status": "ACCEPT",
                "final_price": str(buyer_offer),
                "rounds": round_number,
                "history": history
            }

        # -------------------------------------------------
        # Merchant rejects completely
        # -------------------------------------------------
        if result["status"] == "REJECT":
            return {
                "status": "REJECT",
                "rounds": round_number,
                "history": history
            }

        # -------------------------------------------------
        # Merchant counters
        # -------------------------------------------------
        merchant_price = Decimal(result["counter_price"])

        # -------------------------------------------------
        # Buyer evaluates merchant counter
        # -------------------------------------------------
        buyer_decision = evaluate_merchant_offer(
            buyer_budget=float(buyer_budget),
            merchant_price=float(merchant_price),
            product_name=result["product_name"]
        )

        history[-1]["buyer_decision"] = buyer_decision.decision
        history[-1]["buyer_reason"] = buyer_decision.reason

        # Audit the buyer's evaluation
        db.add(
            AuditEvent(
                negotiation_id=negotiation_id,
                event_type="BUYER_DECISION",
                actor="BUYER_AGENT",
                payload={
                    "decision": buyer_decision.decision,
                    "reason": buyer_decision.reason
                }
            )
        )
        db.commit()

        # -------------------------------------------------
        # Buyer accepts
        # -------------------------------------------------
        if buyer_decision.decision == "ACCEPT":
            # Conclude negotiation as accepted in DB
            negotiation = (
                db.query(Negotiation)
                .filter(Negotiation.id == negotiation_id)
                .first()
            )
            if negotiation:
                negotiation.status = "ACCEPTED"

                # Add accepted offer record
                offer = Offer(
                    negotiation_id=negotiation_id,
                    original_price=Decimal(result["original_price"]),
                    buyer_price=merchant_price,
                    offered_price=merchant_price,
                    discount_percent=(
                        Decimal(result["discount_percent"])
                        if result.get("discount_percent")
                        else Decimal("0")
                    ),
                    margin_percent=(
                        Decimal(result["margin_percent"])
                        if result.get("margin_percent")
                        else Decimal("0")
                    ),
                    status="ACCEPTED",
                    reason="buyer_accepted_merchant_counter"
                )
                db.add(offer)


                db.add(
                    AuditEvent(
                        negotiation_id=negotiation_id,
                        event_type="OFFER_ACCEPTED",
                        actor="BUYER_AGENT",
                        payload={
                            "price": str(merchant_price)
                        }
                    )
                )
                db.commit()

            return {
                "status": "ACCEPT",
                "final_price": str(merchant_price),
                "rounds": round_number,
                "history": history
            }

        # -------------------------------------------------
        # Buyer rejects
        # -------------------------------------------------
        if buyer_decision.decision == "REJECT":
            # Conclude negotiation as rejected in DB
            negotiation = (
                db.query(Negotiation)
                .filter(Negotiation.id == negotiation_id)
                .first()
            )
            if negotiation:
                negotiation.status = "REJECTED"

                db.add(
                    AuditEvent(
                        negotiation_id=negotiation_id,
                        event_type="OFFER_REJECTED",
                        actor="BUYER_AGENT",
                        payload={
                            "reason": buyer_decision.reason
                        }
                    )
                )
                db.commit()

            return {
                "status": "REJECT",
                "rounds": round_number,
                "history": history
            }

        # -------------------------------------------------
        # Buyer wants another negotiation
        # -------------------------------------------------
        next_offer = (buyer_offer + merchant_price) / Decimal("2")
        buyer_offer = next_offer

    # -------------------------------------------------
    # 6. Maximum rounds reached
    # -------------------------------------------------
    negotiation = (
        db.query(Negotiation)
        .filter(Negotiation.id == negotiation_id)
        .first()
    )
    if negotiation:
        negotiation.status = "REJECTED"
        db.add(
            AuditEvent(
                negotiation_id=negotiation_id,
                event_type="OFFER_REJECTED",
                actor="SYSTEM",
                payload={
                    "reason": "maximum_negotiation_rounds_reached"
                }
            )
        )
        db.commit()

    return {
        "status": "REJECT",
        "reason": "maximum_negotiation_rounds_reached",
        "rounds": MAX_ROUNDS,
        "history": history
    }