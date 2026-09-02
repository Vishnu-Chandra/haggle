"""Phase 8A UX State Tests — 15 Scenarios

Runs against the application, database, and deterministic policy engine.
Intent and narration can be controlled at the AI boundary using the established
repository test pattern, ensuring tests run reliably and deterministically without
rate-limiting external APIs.
"""

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.main import app
from app.db.database import SessionLocal
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent

SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
MOUSE_ID = "76787a34-713e-4e42-98cb-14f3195c71ff"
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"


def intent(intent_name, buyer_price=None, quantity=None, product_name=None):
    return {
        "intent": intent_name,
        "buyer_price": buyer_price,
        "quantity": quantity,
        "product_name": product_name,
    }


def make_client(intent_data=None, narration=None):
    if intent_data is not None:
        negotiation_api.extract_buyer_intent = lambda **_: intent_data
    if narration is not None:
        negotiation_api.generate_negotiation_message = narration
    else:
        negotiation_api.generate_negotiation_message = (
            lambda **args: f"Offer: {args.get('policy_output', {}).get('decision', 'OK')}"
        )
    return TestClient(app)


def start(client, product_id=SHIRT_ID, quantity=1):
    response = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": product_id, "quantity": quantity},
    )
    assert response.status_code == 200, response.text
    return response.json()["negotiation_id"]


def chat(client, negotiation_id, message):
    response = client.post(
        f"/api/v1/negotiations/{negotiation_id}/chat",
        json={"message": message},
    )
    return response


def cancel(client, negotiation_id):
    return client.post(f"/api/v1/negotiations/{negotiation_id}/cancel")


def respond(client, negotiation_id, buyer_price, quantity=1, product_id=SHIRT_ID):
    return client.post(
        f"/api/v1/negotiations/{negotiation_id}/respond",
        json={
            "product_id": product_id,
            "buyer_price": buyer_price,
            "quantity": quantity,
            "message": f"I accept ₹{buyer_price}."
        }
    )


def create_order(client, negotiation_id):
    return client.post("/api/v1/orders", json={"negotiation_id": negotiation_id})


# ============================================================
# TEST 1: Bundle offer is NOT automatically accepted
# ============================================================
def test_1_bundle_offer_not_auto_accepted():
    client = make_client(intent("BUNDLE_REQUEST", product_name="mouse", quantity=None))
    nid = start(client, SHIRT_ID)

    response = chat(client, nid, "Add the mouse.")
    assert response.status_code == 200, response.text
    data = response.json()

    # Must be BUNDLE_OFFER, not ACCEPT
    assert data["status"] == "BUNDLE_OFFER"
    assert data["bundle_price"] == "2125.00"
    assert data["counter_price"] == "2125.00"
    assert data["buyer_price"] is None

    # Negotiation in DB must be COUNTERED, not ACCEPTED
    db = SessionLocal()
    try:
        neg = db.query(Negotiation).filter(Negotiation.id == nid).first()
        assert neg.status == "COUNTERED", f"Expected COUNTERED in DB, got {neg.status}"
    finally:
        db.close()


# ============================================================
# TEST 2: Bundle offer explicitly accepted through /respond
# ============================================================
def test_2_bundle_offer_explicitly_accepted():
    client = make_client(intent("BUNDLE_REQUEST", product_name="mouse", quantity=None))
    nid = start(client, SHIRT_ID)

    r1 = chat(client, nid, "Add the mouse.")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "BUNDLE_OFFER"

    # Buyer explicitly accepts the authoritative bundle price ₹2125.00 via /respond
    r2 = respond(client, nid, buyer_price=2125.00, quantity=1, product_id=SHIRT_ID)
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["status"] == "ACCEPT"
    assert d2["buyer_price"] == "2125.00"

    # Verify DB status is now ACCEPTED
    db = SessionLocal()
    try:
        neg = db.query(Negotiation).filter(Negotiation.id == nid).first()
        assert neg.status == "ACCEPTED"
    finally:
        db.close()


# ============================================================
# TEST 3: Cancel negotiation
# ============================================================
def test_3_cancel_negotiation():
    client = make_client()
    nid = start(client, SHIRT_ID)

    r = cancel(client, nid)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "CANCELLED"

    db = SessionLocal()
    try:
        neg = db.query(Negotiation).filter(Negotiation.id == nid).first()
        assert neg.status == "CANCELLED"

        # Verify audit event logged
        audit = (
            db.query(AuditEvent)
            .filter(
                AuditEvent.negotiation_id == nid,
                AuditEvent.event_type == "NEGOTIATION_CANCELLED"
            )
            .first()
        )
        assert audit is not None
        assert audit.actor == "BUYER_AGENT"
        assert audit.payload.get("reason") == "buyer_cancelled"
    finally:
        db.close()


# ============================================================
# TEST 4: Duplicate cancellation is idempotent
# ============================================================
def test_4_duplicate_cancel_idempotent():
    client = make_client()
    nid = start(client, SHIRT_ID)

    r1 = cancel(client, nid)
    assert r1.status_code == 200
    assert r1.json()["status"] == "CANCELLED"

    r2 = cancel(client, nid)
    assert r2.status_code == 200
    assert r2.json()["status"] == "CANCELLED"


# ============================================================
# TEST 5: Quantity persists across follow-up messages
# ============================================================
def test_5_quantity_persists_between_turns():
    client = make_client(intent("QUANTITY_REQUEST", quantity=2, product_name="shirt"))
    nid = start(client, SHIRT_ID)

    r1 = chat(client, nid, "What if I buy 2?")
    assert r1.status_code == 200
    assert r1.json()["quantity"] == 2

    # Follow-up with no explicit quantity in intent
    client = make_client(intent("PRICE_INQUIRY", quantity=None))
    r2 = chat(client, nid, "What is the price for it?")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "COUNTER"
    assert d2["quantity"] == 2
    assert d2["counter_price"] == "1700.00"


# ============================================================
# TEST 6: "do that" uses previous quantity context
# ============================================================
def test_6_do_that_uses_previous_quantity():
    client = make_client(intent("QUANTITY_REQUEST", quantity=2, product_name="shirt"))
    nid = start(client, SHIRT_ID)

    r1 = chat(client, nid, "What if I buy 2?")
    assert r1.status_code == 200

    # Follow-up "do that"
    client = make_client(intent("PRICE_INQUIRY", quantity=None))
    r2 = chat(client, nid, "do that")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "COUNTER"
    assert d2["quantity"] == 2
    assert d2["counter_price"] == "1700.00"


# ============================================================
# TEST 7: "what is the price for it?" uses previous context
# ============================================================
def test_7_price_inquiry_uses_previous_context():
    client = make_client(intent("QUANTITY_REQUEST", quantity=3, product_name="shirt"))
    nid = start(client, SHIRT_ID)

    r1 = chat(client, nid, "What if I buy 3?")
    assert r1.status_code == 200

    client = make_client(intent("PRICE_INQUIRY", quantity=None))
    r2 = chat(client, nid, "What is the price for it?")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "COUNTER"
    assert d2["quantity"] == 3
    assert d2["counter_price"] == "2550.00"


# ============================================================
# TEST 8: Counter acceptance requires backend confirmation via /respond
# ============================================================
def test_8_counter_acceptance_requires_backend_confirmation():
    client = make_client(intent("PRICE_OFFER", buyer_price=2000, quantity=3))
    nid = start(client, SHIRT_ID)

    r1 = chat(client, nid, "I'll buy 3 shirts for ₹2000.")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "COUNTER"
    counter_price = float(d1["counter_price"])

    # Accepting counter via /respond
    r2 = respond(client, nid, buyer_price=counter_price, quantity=3, product_id=SHIRT_ID)
    assert r2.status_code == 200
    assert r2.json()["status"] == "ACCEPT"


# ============================================================
# TEST 9: Rejected negotiation cannot create order
# ============================================================
def test_9_rejected_negotiation_cannot_create_order():
    client = make_client()
    nid = start(client, SHIRT_ID)

    # Reject negotiation
    r_rej = client.post(f"/api/v1/negotiations/{nid}/reject")
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "REJECTED"

    # Attempt to create order
    r_ord = create_order(client, nid)
    assert r_ord.status_code == 409
    assert "accepted negotiation" in r_ord.json()["detail"]


# ============================================================
# TEST 10: Cancelled negotiation cannot create order
# ============================================================
def test_10_cancelled_negotiation_cannot_create_order():
    client = make_client()
    nid = start(client, SHIRT_ID)

    # Cancel negotiation
    r_cancel = cancel(client, nid)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "CANCELLED"

    # Attempt to create order
    r_ord = create_order(client, nid)
    assert r_ord.status_code == 409
    assert "accepted negotiation" in r_ord.json()["detail"]


# ============================================================
# TEST 11: Zero quantity rejected
# ============================================================
def test_11_zero_quantity_rejected():
    client = make_client(intent("QUANTITY_REQUEST", quantity=0))
    nid = start(client, SHIRT_ID)

    r = chat(client, nid, "I want 0 shirts.")
    assert r.status_code == 200
    assert r.json()["status"] == "REJECT"
    assert "greater than zero" in r.json()["message"]


# ============================================================
# TEST 12: Insufficient quantity rejected
# ============================================================
def test_12_insufficient_quantity_rejected():
    client = make_client(intent("QUANTITY_REQUEST", quantity=100))
    nid = start(client, SHIRT_ID)

    r = chat(client, nid, "I want 100 shirts.")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "REJECT"
    assert "available" in data["message"]


# ============================================================
# TEST 13: Simple price inquiry does not create fake Offer
# ============================================================
def test_13_simple_price_inquiry_no_fake_offer():
    client = make_client(intent("PRICE_INQUIRY", quantity=None))
    nid = start(client, SHIRT_ID)

    r = chat(client, nid, "What's your best price?")
    assert r.status_code == 200
    assert r.json()["status"] == "COUNTER"

    # Ensure no Offer with buyer_price=0 exists
    db = SessionLocal()
    try:
        offers = db.query(Offer).filter(Offer.negotiation_id == nid).all()
        for off in offers:
            assert off.buyer_price != Decimal("0")
    finally:
        db.close()


# ============================================================
# TEST 14: Simple price inquiry does not create buyer_price=0 in response
# ============================================================
def test_14_simple_price_inquiry_buyer_price_is_none():
    client = make_client(intent("PRICE_INQUIRY", quantity=None))
    nid = start(client, SHIRT_ID)

    r = chat(client, nid, "What is the price for it?")
    assert r.status_code == 200
    data = r.json()
    assert data["buyer_price"] is None
    assert data["counter_price"] is not None


# ============================================================
# TEST 15: Old bundle offer cannot be accepted after a newer offer replaces it
# ============================================================
def test_15_stale_bundle_offer_cannot_be_accepted():
    client = make_client(intent("BUNDLE_REQUEST", product_name="mouse", quantity=None))
    nid = start(client, SHIRT_ID)

    # 1. Generate bundle offer for ₹2125.00
    r1 = chat(client, nid, "Add the mouse.")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["status"] == "BUNDLE_OFFER"
    old_bundle_price = 2125.00

    # 2. A newer price offer / counter offer supersedes the bundle offer
    client = make_client(intent("PRICE_OFFER", buyer_price=700, quantity=1))
    r2 = chat(client, nid, "Can you do ₹700 for the shirt instead?")
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["status"] == "COUNTER"

    # 3. Attempting to accept the old bundle price now should be rejected with 409
    r3 = respond(client, nid, buyer_price=old_bundle_price, quantity=1, product_id=SHIRT_ID)
    assert r3.status_code == 409
    assert "no longer valid" in r3.json()["detail"] or "replaced" in r3.json()["detail"]
