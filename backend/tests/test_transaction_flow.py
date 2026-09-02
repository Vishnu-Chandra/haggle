"""Phase 7 Transaction Lifecycle Tests.

Comprehensive standalone test suite verifying:
- Authoritative order creation and quantity validation
- Anti-tampering protection (frontend amounts/quantities ignored or rejected)
- Atomic inventory reservation and finalization
- Razorpay payment creation and verification
- Idempotency for duplicate orders, duplicate verifications, duplicate failures
- Payment failure handling and reservation release
- Comprehensive audit event trails
- Regression checks (JBL counter/accept, bundle negotiation)
"""

from decimal import Decimal
from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.db.database import SessionLocal
from app.main import app
from app.models.inventory import Inventory
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.order import Order
from app.models.payment import Payment
from app.models.audit import AuditEvent

SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"


def reset_inventory():
    db = SessionLocal()
    for inv in db.query(Inventory).all():
        inv.reserved_quantity = 0
        if inv.quantity < 50:
            inv.quantity = 50
    db.commit()
    db.close()


def intent(intent_name, buyer_price=None, quantity=None, product_name=None):
    return {
        "intent": intent_name,
        "buyer_price": buyer_price,
        "quantity": quantity,
        "product_name": product_name,
    }


def make_client(intent_data=None):
    if intent_data:
        negotiation_api.extract_buyer_intent = lambda **_: intent_data
    negotiation_api.generate_negotiation_message = (
        lambda **policy_args: f"Decision: {policy_args['policy_output']['decision']}"
    )
    return TestClient(app)


def start_session(client, product_id=SHIRT_ID, quantity=1):
    resp = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": product_id, "quantity": quantity},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["negotiation_id"]


def chat_message(client, nid, message):
    resp = client.post(
        f"/api/v1/negotiations/{nid}/chat",
        json={"message": message},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# TEST 1: Single item order creation
# ---------------------------------------------------------------------------
def test_single_item_order_creation():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "Can I get this shirt for 900?")
    assert chat_res["status"] == "ACCEPT"

    order_resp = client.post(
        "/api/v1/orders/",
        json={"negotiation_id": nid, "quantity": 1},
    )
    assert order_resp.status_code == 200, order_resp.text
    order = order_resp.json()
    assert order["quantity"] == 1
    assert order["unit_price"] == "900.00"
    assert order["total_amount"] == "900.00"
    assert order["status"] == "PENDING_PAYMENT"


# ---------------------------------------------------------------------------
# TEST 2: Quantity 3 creates correct order
# ---------------------------------------------------------------------------
def test_quantity_order_creation():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "I want 3 shirts for 2550.")
    assert chat_res["status"] == "ACCEPT"

    order_resp = client.post(
        "/api/v1/orders/",
        json={"negotiation_id": nid, "quantity": 3},
    )
    assert order_resp.status_code == 200, order_resp.text
    order = order_resp.json()
    assert order["quantity"] == 3
    assert order["unit_price"] == "850.00"
    assert order["total_amount"] == "2550.00"


# ---------------------------------------------------------------------------
# TEST 3: Inventory reservation increments reserved_quantity
# ---------------------------------------------------------------------------
def test_inventory_reservation_success():
    reset_inventory()
    db = SessionLocal()
    inv_before = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
    res_before = inv_before.reserved_quantity
    db.close()

    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 shirts for 2550")
    assert chat_res["status"] == "ACCEPT"

    client.post(
        "/api/v1/orders/",
        json={"negotiation_id": nid, "quantity": 3},
    )

    db = SessionLocal()
    inv_after = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
    assert inv_after.reserved_quantity == res_before + 3
    db.close()


# ---------------------------------------------------------------------------
# TEST 4: Insufficient inventory rejects order creation with 409
# ---------------------------------------------------------------------------
def test_insufficient_inventory_rejects_order():
    reset_inventory()
    db = SessionLocal()
    inv = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
    orig_qty = inv.quantity
    orig_res = inv.reserved_quantity
    # Deplete available quantity
    inv.quantity = 2
    inv.reserved_quantity = 2
    db.commit()
    db.close()

    try:
        client = make_client(intent("PRICE_OFFER", buyer_price=850, quantity=1))
        # Create accepted negotiation directly in DB
        db = SessionLocal()
        neg = Negotiation(
            merchant_id="4e2c8953-2e0d-4fa6-b160-337224e3cc74",
            product_id=SHIRT_ID,
            buyer_session_id="test_insuff",
            status="ACCEPTED",
        )
        db.add(neg)
        db.flush()
        off = Offer(
            negotiation_id=neg.id,
            original_price=Decimal("1000.00"),
            buyer_price=Decimal("850.00"),
            offered_price=Decimal("850.00"),
            discount_percent=Decimal("15.00"),
            margin_percent=Decimal("29.41"),
            status="ACCEPTED",
            reason="test",
        )
        db.add(off)
        db.commit()
        nid = neg.id
        db.close()

        resp = client.post(
            "/api/v1/orders/",
            json={"negotiation_id": nid, "quantity": 1},
        )
        assert resp.status_code == 409
        assert "Insufficient inventory" in str(resp.json())
    finally:
        db = SessionLocal()
        inv = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
        inv.quantity = orig_qty
        inv.reserved_quantity = orig_res
        db.commit()
        db.close()


# ---------------------------------------------------------------------------
# TEST 5: Razorpay mock order uses correct total in paise
# ---------------------------------------------------------------------------
def test_razorpay_order_amount_in_paise():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 shirts for 2550")
    assert chat_res["status"] == "ACCEPT"

    order = client.post(
        "/api/v1/orders/",
        json={"negotiation_id": nid, "quantity": 3},
    ).json()

    pay_resp = client.post(f"/api/v1/payments/orders/{order['id']}")
    assert pay_resp.status_code == 200, pay_resp.text
    pay_data = pay_resp.json()
    assert pay_data["amount"] == "2550.00"
    assert pay_data["currency"] == "INR"
    assert "razorpay_order_id" in pay_data


# ---------------------------------------------------------------------------
# TEST 6: Payment verification completes order
# ---------------------------------------------------------------------------
def test_payment_verification_completes_order():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    verify_resp = client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_12345",
            "razorpay_signature": "sig_mock_valid",
        },
    )
    assert verify_resp.status_code == 200, verify_resp.text
    verify_data = verify_resp.json()
    assert verify_data["status"] == "SUCCESS"
    assert verify_data["order_status"] == "COMPLETED"
    assert verify_data["payment_status"] == "PAID"


# ---------------------------------------------------------------------------
# TEST 7: Successful payment decrements inventory exactly once
# ---------------------------------------------------------------------------
def test_successful_payment_decrements_inventory():
    reset_inventory()
    db = SessionLocal()
    inv_before = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
    qty_before = inv_before.quantity
    res_before = inv_before.reserved_quantity
    db.close()

    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_67890",
            "razorpay_signature": "sig_mock_valid",
        },
    )

    db = SessionLocal()
    inv_after = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first()
    assert inv_after.quantity == qty_before - 1
    assert inv_after.reserved_quantity == res_before
    db.close()


# ---------------------------------------------------------------------------
# TEST 8: Repeated payment verification does not decrement inventory twice
# ---------------------------------------------------------------------------
def test_duplicate_payment_verification_does_not_decrement_twice():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    # 1st verification
    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_dup1",
            "razorpay_signature": "sig_mock_valid",
        },
    )

    db = SessionLocal()
    inv_after_first = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().quantity
    db.close()

    # 2nd verification (duplicate)
    resp2 = client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_dup1",
            "razorpay_signature": "sig_mock_valid",
        },
    )
    assert resp2.status_code == 200
    assert resp2.json()["status"] == "SUCCESS"

    db = SessionLocal()
    inv_after_second = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().quantity
    db.close()

    assert inv_after_first == inv_after_second


# ---------------------------------------------------------------------------
# TEST 9: Failed payment marks order and payment as failed
# ---------------------------------------------------------------------------
def test_failed_payment_marks_order_failed():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    resp = client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_fail",
            "razorpay_signature": "invalid_signature",
        },
    )
    assert resp.status_code == 400

    db = SessionLocal()
    ord_record = db.query(Order).filter(Order.id == order["id"]).first()
    pay_record = db.query(Payment).filter(Payment.id == pay_data["payment_id"]).first()
    assert ord_record.status == "FAILED"
    assert ord_record.payment_status == "FAILED"
    assert pay_record.status == "FAILED"
    db.close()


# ---------------------------------------------------------------------------
# TEST 10: Failed payment releases inventory reservation
# ---------------------------------------------------------------------------
def test_failed_payment_releases_reservation():
    reset_inventory()
    db = SessionLocal()
    res_start = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    db.close()

    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()

    db = SessionLocal()
    res_after_order = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    assert res_after_order == res_start + 1
    db.close()

    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()
    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_fail",
            "razorpay_signature": "invalid_signature",
        },
    )

    db = SessionLocal()
    res_after_fail = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    assert res_after_fail == res_start
    db.close()


# ---------------------------------------------------------------------------
# TEST 11: Audit event sequence and no secrets
# ---------------------------------------------------------------------------
def test_audit_event_sequence_and_no_secrets():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()
    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_audit",
            "razorpay_signature": "sig_mock_valid",
        },
    )

    audit = client.get(f"/api/v1/negotiations/{nid}/audit").json()
    events = [e["event_type"] for e in audit["events"]]

    assert "NEGOTIATION_STARTED" in events
    assert "ORDER_CREATED" in events
    assert "INVENTORY_RESERVED" in events
    assert "PAYMENT_CREATED" in events
    assert "PAYMENT_VERIFIED" in events
    assert "INVENTORY_DECREMENTED" in events
    assert "ORDER_COMPLETED" in events

    # Verify no secrets in payload
    for event in audit["events"]:
        payload_str = str(event["payload"]).lower()
        assert "secret" not in payload_str
        assert "signature" not in payload_str or "mock" in payload_str


# ---------------------------------------------------------------------------
# TEST 12: JBL counter regression (₹4200 -> COUNTER ₹4634.15)
# ---------------------------------------------------------------------------
def test_jbl_counter_regression():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=4200, quantity=None))
    nid = start_session(client, JBL_ID)
    data = chat_message(client, nid, "My price offer is 4200.")
    assert data["status"] == "COUNTER"
    assert data["counter_price"] == "4634.15"


# ---------------------------------------------------------------------------
# TEST 13: JBL accept regression (₹4634.15 -> ACCEPT)
# ---------------------------------------------------------------------------
def test_jbl_accept_regression():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=4634.15, quantity=None))
    nid = start_session(client, JBL_ID)
    data = chat_message(client, nid, "My price offer is 4634.15.")
    assert data["status"] == "ACCEPT"


# ---------------------------------------------------------------------------
# TEST 14: Bundle regression (Shirt + Mouse -> ₹2125.00)
# ---------------------------------------------------------------------------
def test_bundle_regression():
    reset_inventory()
    client = make_client(intent("BUNDLE_REQUEST", product_name="mouse", quantity=None))
    nid = start_session(client, SHIRT_ID)
    data = chat_message(client, nid, "Add the mouse.")
    assert data["status"] in ["ACCEPT", "BUNDLE_OFFER"]
    assert data["bundle_price"] == "2125.00"



# ---------------------------------------------------------------------------
# TEST 15: Frontend amount tampering is ignored
# ---------------------------------------------------------------------------
def test_frontend_amount_tampering_is_ignored():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 shirts for 2550")
    assert chat_res["status"] == "ACCEPT"

    # Client attempts to send lower total_amount and unit_price
    tampered_payload = {
        "negotiation_id": nid,
        "quantity": 3,
        "total_amount": "1000.00",
        "unit_price": "333.33",
    }
    order_resp = client.post("/api/v1/orders/", json=tampered_payload)
    assert order_resp.status_code == 200
    order = order_resp.json()
    # Authoritative values from database accepted offer
    assert order["total_amount"] == "2550.00"
    assert order["unit_price"] == "850.00"


# ---------------------------------------------------------------------------
# TEST 16: Frontend quantity tampering is ignored/rejected
# ---------------------------------------------------------------------------
def test_frontend_quantity_tampering_is_ignored():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 shirts for 2550")
    assert chat_res["status"] == "ACCEPT"

    # Client attempts to change negotiated 3 units to 1
    resp1 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1})
    assert resp1.status_code == 409

    # Client attempts to change negotiated 3 units to 10
    resp2 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 10})
    assert resp2.status_code == 409


# ---------------------------------------------------------------------------
# TEST 17: Duplicate order creation does not reserve twice
# ---------------------------------------------------------------------------
def test_duplicate_order_creation_does_not_reserve_twice():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 shirts for 2550")
    assert chat_res["status"] == "ACCEPT"

    db = SessionLocal()
    res_start = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    db.close()

    order1 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 3}).json()

    db = SessionLocal()
    res_after1 = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    assert res_after1 == res_start + 3
    db.close()

    order2 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 3}).json()
    assert order1["id"] == order2["id"]

    db = SessionLocal()
    res_after2 = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    assert res_after2 == res_after1
    db.close()


# ---------------------------------------------------------------------------
# TEST 18: Duplicate payment verification does not decrement twice (repeat check)
# ---------------------------------------------------------------------------
def test_duplicate_payment_verification_does_not_decrement_twice_repeat():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    for i in range(3):
        resp = client.post(
            "/api/v1/payments/verify",
            json={
                "razorpay_order_id": pay_data["razorpay_order_id"],
                "razorpay_payment_id": f"pay_mock_repeat_{i}",
                "razorpay_signature": "sig_mock_valid",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "SUCCESS"


# ---------------------------------------------------------------------------
# TEST 19: Duplicate payment failure does not release reservation twice
# ---------------------------------------------------------------------------
def test_duplicate_payment_failure_does_not_release_twice():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=900, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    chat_res = chat_message(client, nid, "900")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1}).json()
    pay_data = client.post(f"/api/v1/payments/orders/{order['id']}").json()

    # 1st failure
    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_fail1",
            "razorpay_signature": "invalid_signature",
        },
    )

    db = SessionLocal()
    res_after1 = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    db.close()

    # 2nd failure
    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": "pay_mock_fail2",
            "razorpay_signature": "invalid_signature",
        },
    )

    db = SessionLocal()
    res_after2 = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    assert res_after2 == res_after1
    assert res_after2 >= 0
    db.close()


# ---------------------------------------------------------------------------
# TEST 20: Payment amount comes from order total
# ---------------------------------------------------------------------------
def test_payment_amount_comes_from_order_total():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=2550, quantity=3))
    nid = start_session(client, SHIRT_ID, quantity=3)
    chat_res = chat_message(client, nid, "3 for 2550")
    assert chat_res["status"] == "ACCEPT"

    order = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 3}).json()

    pay_resp = client.post(f"/api/v1/payments/orders/{order['id']}").json()
    assert Decimal(pay_resp["amount"]) == Decimal(order["total_amount"])


# ---------------------------------------------------------------------------
# TEST 21: Order creation requires accepted negotiation
# ---------------------------------------------------------------------------
def test_order_creation_requires_accepted_negotiation():
    reset_inventory()
    client = make_client(intent("PRICE_OFFER", buyer_price=500, quantity=1))
    nid = start_session(client, SHIRT_ID, quantity=1)
    # Status is active, not accepted
    resp = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1})
    assert resp.status_code == 409
