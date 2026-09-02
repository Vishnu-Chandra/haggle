"""
Phase 8C Product Details, Bundle Navigation & Cart Segregation Test Suite

Tests:
1. Product lookup by ID returns authoritative backend product fields.
2. Product lookup with invalid ID returns 404.
3. Bundle offer response includes full product objects with UUID, name, price.
4. Primary product in bundle has authoritative ID and listed price.
5. Secondary/bundled product in bundle has authoritative ID and listed price.
6. Bundle offer price remains deterministic and unchanged.
7. Explicit bundle acceptance preserves backend-calculated total.
8. Normal product catalog price is untouched by negotiation.
9. Separate negotiations on resolved bundled product work independently.
"""

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.main import app
from app.db.database import SessionLocal
from app.models.product import Product

SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
MOUSE_ID = "76787a34-713e-4e42-98cb-14f3195c71ff"


def make_client(intent_data=None):
    if intent_data is not None:
        negotiation_api.extract_buyer_intent = lambda **_: intent_data
    negotiation_api.generate_negotiation_message = (
        lambda **args: f"Offer: {args.get('policy_output', {}).get('decision', 'OK')}"
    )
    return TestClient(app)


def test_1_get_product_by_id_returns_authoritative_data():
    client = TestClient(app)
    res = client.get(f"/api/v1/products/{SHIRT_ID}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == SHIRT_ID
    assert data["name"] == "Audit Test Shirt"
    assert data["price"] == "1000.00"
    assert data["active"] is True


def test_2_get_product_by_invalid_id_returns_404():
    client = TestClient(app)
    res = client.get("/api/v1/products/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404
    assert "not found" in res.json()["detail"].lower()


def test_3_bundle_offer_contains_structured_products():
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "shirt",
        "quantity": 1
    })
    
    # Start on Mouse
    start_res = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": MOUSE_ID, "quantity": 1},
    )
    nid = start_res.json()["negotiation_id"]
    
    # Chat to request bundle with shirt
    r = client.post(
        f"/api/v1/negotiations/{nid}/chat",
        json={"message": "Can I bundle the shirt?"}
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "BUNDLE_OFFER"
    
    products = data.get("bundle_products")
    assert products is not None
    assert len(products) == 2
    
    # Verify primary product (Mouse)
    p_primary = next(p for p in products if p["id"] == MOUSE_ID)
    assert p_primary["name"] == "Wireless Mouse"
    assert p_primary["price"] == "1500.00"
    
    # Verify secondary product (Shirt)
    p_secondary = next(p for p in products if p["id"] == SHIRT_ID)
    assert p_secondary["name"] == "Audit Test Shirt"
    assert p_secondary["price"] == "1000.00"


def test_4_bundle_price_and_savings_are_deterministic():
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "shirt",
        "quantity": 1
    })
    start_res = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": MOUSE_ID, "quantity": 1},
    )
    nid = start_res.json()["negotiation_id"]
    
    r = client.post(
        f"/api/v1/negotiations/{nid}/chat",
        json={"message": "Add shirt to bundle"}
    )
    data = r.json()
    assert data["bundle_price"] == "2125.00"
    assert data["savings"] == "375.00"
    assert data["discount_percent"] == "15.00"


def test_5_explicit_bundle_acceptance_records_deal():
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "shirt",
        "quantity": 1
    })
    start_res = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": MOUSE_ID, "quantity": 1},
    )
    nid = start_res.json()["negotiation_id"]
    
    # Trigger bundle
    client.post(f"/api/v1/negotiations/{nid}/chat", json={"message": "Add shirt"})
    
    # Explicitly accept ₹2125.00
    r = client.post(
        f"/api/v1/negotiations/{nid}/respond",
        json={
            "product_id": MOUSE_ID,
            "buyer_price": 2125.00,
            "quantity": 1,
            "message": "I accept the bundle offer of ₹2125.00."
        }
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ACCEPT"
    assert data["total_amount"] == "2125.00"


def test_6_normal_product_catalog_price_remains_intact():
    client = TestClient(app)
    res_mouse = client.get(f"/api/v1/products/{MOUSE_ID}")
    assert res_mouse.json()["price"] == "1500.00"
    
    res_shirt = client.get(f"/api/v1/products/{SHIRT_ID}")
    assert res_shirt.json()["price"] == "1000.00"
