"""
Phase 9A: Secure Cart & Checkout Integrity Test Suite

Covers:
1. Normal cart uses current DB product price.
2. Client cannot reduce normal price to ₹1 (client prices ignored).
3. Negotiated cart uses accepted Offer price.
4. Client cannot modify negotiated price.
5. Client cannot modify negotiated quantity.
6. Cancelled negotiation cannot checkout.
7. Rejected negotiation cannot checkout.
8. Non-accepted negotiation cannot checkout.
9. Product/negotiation mismatch is rejected.
10. Insufficient inventory is rejected.
11. Duplicate order creation does not reserve twice.
12. Changing product price after adding to cart uses the new DB price at checkout.
13. Accepted negotiated price remains authoritative even if catalog price changes.
14. Correct unit price is derived from negotiated total / quantity.
15. Inventory is not reserved when validation fails.
"""

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.main import app
from app.db.database import SessionLocal
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.order import Order

SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
MOUSE_ID = "76787a34-713e-4e42-98cb-14f3195c71ff"
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"


def make_client(intent_data=None):
    if intent_data is not None:
        negotiation_api.extract_buyer_intent = lambda **_: intent_data
    negotiation_api.generate_negotiation_message = (
        lambda **args: f"Offer: {args.get('policy_output', {}).get('decision', 'OK')}"
    )
    return TestClient(app)


def test_1_normal_cart_uses_current_db_product_price():
    client = TestClient(app)
    # Checkout 2 units of Audit Test Shirt (DB price = 1000.00)
    res = client.post("/api/v1/orders/", json={
        "product_id": SHIRT_ID,
        "quantity": 2
    })
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["product_id"] == SHIRT_ID
    assert data["quantity"] == 2
    assert data["unit_price"] == "1000.00"
    assert data["total_amount"] == "2000.00"
    assert data["negotiation_id"] is None


def test_2_client_cannot_reduce_normal_price():
    client = TestClient(app)
    # Attempting to tamper by sending fake price / discount in request payload
    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "quantity": 1,
        "price": "1.00",
        "total_amount": "1.00",
        "unit_price": "1.00"
    })
    assert res.status_code == 200, res.text
    data = res.json()
    # Backend strictly used DB price (1500.00) and completely ignored "1.00"
    assert data["unit_price"] == "1500.00"
    assert data["total_amount"] == "1500.00"


def test_3_negotiated_cart_uses_accepted_offer_price():
    client = make_client()
    # Start negotiation on mouse
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    # Accept negotiated price ₹1275.00
    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 1275.00,
        "quantity": 1,
        "message": "I accept 1275."
    })

    # Checkout negotiated order
    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 1
    })
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["unit_price"] == "1275.00"
    assert data["total_amount"] == "1275.00"
    assert data["negotiation_id"] == nid


def test_4_client_cannot_modify_negotiated_price():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 1275.00,
        "quantity": 1,
        "message": "I accept 1275."
    })

    # Client tries to send price of ₹50.00
    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 1,
        "price": "50.00",
        "total_amount": "50.00"
    })
    assert res.status_code == 200, res.text
    data = res.json()
    # Authoritative agreed offer price ₹1275.00 is used
    assert data["total_amount"] == "1275.00"
    assert data["unit_price"] == "1275.00"


def test_5_client_cannot_modify_negotiated_quantity():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 2})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 2550.00,
        "quantity": 2,
        "message": "I accept 2550 for 2."
    })

    # Client attempts to change quantity from 2 to 5 at checkout
    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 5
    })
    assert res.status_code == 409
    assert "does not match negotiated quantity" in res.json()["detail"]


def test_6_cancelled_negotiation_cannot_checkout():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/cancel")

    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 1
    })
    assert res.status_code == 409
    assert "cancelled" in res.json()["detail"].lower()


def test_7_rejected_negotiation_cannot_checkout():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/reject")

    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 1
    })
    assert res.status_code == 409
    assert "rejected" in res.json()["detail"].lower()


def test_8_non_accepted_negotiation_cannot_checkout():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    # Negotiation is currently ACTIVE / COUNTERED, not ACCEPTED
    res = client.post("/api/v1/orders/", json={
        "product_id": MOUSE_ID,
        "negotiation_id": nid,
        "quantity": 1
    })
    assert res.status_code == 409
    assert "accepted" in res.json()["detail"].lower()


def test_9_product_negotiation_mismatch_is_rejected():
    client = make_client()
    # Negotiation on MOUSE
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 1275.00,
        "quantity": 1,
        "message": "I accept 1275."
    })

    # Checkout passes SHIRT_ID with MOUSE negotiation
    res = client.post("/api/v1/orders/", json={
        "product_id": SHIRT_ID,
        "negotiation_id": nid,
        "quantity": 1
    })
    assert res.status_code == 409
    assert "match" in res.json()["detail"].lower()


def test_10_insufficient_inventory_is_rejected():
    client = TestClient(app)
    # Request huge quantity
    res = client.post("/api/v1/orders/", json={
        "product_id": SHIRT_ID,
        "quantity": 999999
    })
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert "insufficient" in str(detail).lower()


def test_11_duplicate_order_creation_does_not_reserve_twice():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 1275.00,
        "quantity": 1,
        "message": "I accept 1275."
    })

    db = SessionLocal()
    inv_before = db.query(Inventory).filter(Inventory.product_id == MOUSE_ID).first().reserved_quantity
    db.close()

    # First checkout
    res1 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1})
    assert res1.status_code == 200
    order_id_1 = res1.json()["id"]

    # Second checkout (idempotent duplicate)
    res2 = client.post("/api/v1/orders/", json={"negotiation_id": nid, "quantity": 1})
    assert res2.status_code == 200
    order_id_2 = res2.json()["id"]

    assert order_id_1 == order_id_2

    db = SessionLocal()
    inv_after = db.query(Inventory).filter(Inventory.product_id == MOUSE_ID).first().reserved_quantity
    db.close()

    # Reserved quantity increased by exactly 1, not 2
    assert inv_after == inv_before + 1


def test_12_changing_product_price_uses_new_db_price_for_normal_cart():
    db = SessionLocal()
    product = db.query(Product).filter(Product.id == SHIRT_ID).first()
    original_price = product.price
    try:
        # Temporarily update catalog price to 1200.00
        product.price = Decimal("1200.00")
        db.commit()

        client = TestClient(app)
        res = client.post("/api/v1/orders/", json={
            "product_id": SHIRT_ID,
            "quantity": 1
        })
        assert res.status_code == 200
        data = res.json()
        assert data["unit_price"] == "1200.00"
        assert data["total_amount"] == "1200.00"
    finally:
        product.price = original_price
        db.commit()
        db.close()


def test_13_accepted_negotiated_price_remains_authoritative_when_catalog_price_changes():
    client = make_client()
    s = client.post("/api/v1/negotiations/start", json={"product_id": MOUSE_ID, "quantity": 1})
    nid = s.json()["negotiation_id"]

    # Accepted deal at 1275.00
    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": MOUSE_ID,
        "buyer_price": 1275.00,
        "quantity": 1,
        "message": "I accept 1275."
    })

    db = SessionLocal()
    mouse = db.query(Product).filter(Product.id == MOUSE_ID).first()
    original_price = mouse.price
    try:
        # Change catalog price to 2000.00
        mouse.price = Decimal("2000.00")
        db.commit()

        # Checkout negotiated order
        res = client.post("/api/v1/orders/", json={
            "product_id": MOUSE_ID,
            "negotiation_id": nid,
            "quantity": 1
        })
        assert res.status_code == 200
        data = res.json()
        # Negotiated price remains 1275.00
        assert data["total_amount"] == "1275.00"
        assert data["unit_price"] == "1275.00"
    finally:
        mouse.price = original_price
        db.commit()
        db.close()


def test_14_correct_unit_price_is_derived_from_negotiated_total_and_quantity():
    client = make_client()
    # 3 units of Shirt
    s = client.post("/api/v1/negotiations/start", json={"product_id": SHIRT_ID, "quantity": 3})
    nid = s.json()["negotiation_id"]

    # Total ₹2700 for 3 units
    client.post(f"/api/v1/negotiations/{nid}/respond", json={
        "product_id": SHIRT_ID,
        "buyer_price": 2700.00,
        "quantity": 3,
        "message": "I accept 2700 for 3."
    })

    res = client.post("/api/v1/orders/", json={
        "product_id": SHIRT_ID,
        "negotiation_id": nid,
        "quantity": 3
    })
    assert res.status_code == 200
    data = res.json()
    assert data["quantity"] == 3
    assert data["total_amount"] == "2700.00"
    assert data["unit_price"] == "900.00"


def test_15_inventory_is_not_reserved_when_validation_fails():
    db = SessionLocal()
    inv_before = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    db.close()

    client = TestClient(app)
    # Invalid quantity (-1)
    res = client.post("/api/v1/orders/", json={
        "product_id": SHIRT_ID,
        "quantity": -1
    })
    assert res.status_code == 400

    db = SessionLocal()
    inv_after = db.query(Inventory).filter(Inventory.product_id == SHIRT_ID).first().reserved_quantity
    db.close()

    assert inv_after == inv_before
