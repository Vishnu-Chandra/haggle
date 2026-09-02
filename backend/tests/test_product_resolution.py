"""
Phase 8B Product Resolution & UX Hardening Test Suite

Covers:
1. "shirt" resolves to Audit Test Shirt
2. "shirts" resolves to Audit Test Shirt
3. "t shirt" resolves correctly
4. "t shirts" resolves correctly
5. Exact "Audit Test Shirt" resolves correctly
6. Semantic product phrase resolves correctly
7. Same-merchant filtering is enforced
8. Cross-merchant product is never returned
9. No-match query returns clarification/no match
10. Ambiguous results require clarification
11. Exact match takes precedence over semantic search
12. Bundle flow uses resolved product
13. Bundle price remains deterministic
14. LLM cannot override resolved product ID
15. LLM cannot override bundle price
16. Accepted negotiation response contains unit_price and total_amount
17. Chat response on accept contains unit_price and total_amount
18. Rejected negotiation cannot be chatted with
19. Cancelled negotiation cannot be chatted with
20. Product resolution audit event is recorded
"""

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.main import app
from app.db.database import SessionLocal
from app.models.product import Product
from app.models.negotiation import Negotiation
from app.models.audit import AuditEvent
from app.services.product_resolver import (
    resolve_product,
    normalize_product_text,
    find_normalized_candidates,
    find_semantic_candidates,
    ResolutionResult
)

SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
MOUSE_ID = "76787a34-713e-4e42-98cb-14f3195c71ff"
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"
MERCHANT_1 = "4e2c8953-2e0d-4fa6-b160-337224e3cc74"
MERCHANT_2 = "8a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d"


class MockProduct:
    def __init__(self, id, name, description="", brand="", category="", merchant_id=MERCHANT_1):
        self.id = id
        self.name = name
        self.description = description
        self.brand = brand
        self.category = category
        self.merchant_id = merchant_id
        self.active = True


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


def start(client, product_id=MOUSE_ID, quantity=1):
    response = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": product_id, "quantity": quantity},
    )
    assert response.status_code == 200, response.text
    return response.json()["negotiation_id"]


def chat(client, negotiation_id, message):
    return client.post(
        f"/api/v1/negotiations/{negotiation_id}/chat",
        json={"message": message},
    )


def respond(client, negotiation_id, buyer_price, quantity=1, product_id=MOUSE_ID):
    return client.post(
        f"/api/v1/negotiations/{negotiation_id}/respond",
        json={
            "product_id": product_id,
            "buyer_price": buyer_price,
            "quantity": quantity,
            "message": f"I accept ₹{buyer_price}."
        }
    )


# ============================================================
# RESOLVER UNIT TESTS (1 - 11)
# ============================================================

def test_1_shirt_resolves_to_audit_test_shirt():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Cotton test shirt", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Optical mouse", "Logitech", "electronics")
    res = resolve_product("shirt", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.product.id == SHIRT_ID
    assert res.product.name == "Audit Test Shirt"


def test_2_shirts_plural_resolves():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Cotton test shirt", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Optical mouse", "Logitech", "electronics")
    res = resolve_product("shirts", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.product.id == SHIRT_ID


def test_3_t_shirt_resolves():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Cotton test shirt", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Optical mouse", "Logitech", "electronics")
    res = resolve_product("t shirt", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.product.id == SHIRT_ID


def test_4_t_shirts_resolves():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Cotton test shirt", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Optical mouse", "Logitech", "electronics")
    res = resolve_product("t-shirts", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.product.id == SHIRT_ID

    res2 = resolve_product("t shirts", [p1, p2])
    assert res2.status == "RESOLVED"
    assert res2.product.id == SHIRT_ID


def test_5_exact_audit_test_shirt_resolves():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Cotton test shirt", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Optical mouse", "Logitech", "electronics")
    res = resolve_product("Audit Test Shirt", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.method == "EXACT"
    assert res.confidence == 1.0
    assert res.product.id == SHIRT_ID


def test_6_semantic_product_phrase_resolves():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", "Premium cotton apparel for tests", "Haggle", "clothing")
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", "Ergonomic bluetooth pointer device", "Logitech", "electronics")
    res = resolve_product("cotton apparel", [p1, p2])
    assert res.status == "RESOLVED"
    assert res.product.id == SHIRT_ID


def test_7_same_merchant_filtering_enforced():
    # Only Merchant 1 products should be in candidate_products list
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", merchant_id=MERCHANT_1)
    p3 = MockProduct(JBL_ID, "JBL Tune 770NC", merchant_id=MERCHANT_2)
    
    # candidate_products has only p1 (merchant 1)
    res = resolve_product("shirt", [p1], [p1, p3])
    assert res.status == "RESOLVED"
    assert res.product.merchant_id == MERCHANT_1


def test_8_cross_merchant_product_never_returned():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", merchant_id=MERCHANT_1)
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", merchant_id=MERCHANT_1)
    p3 = MockProduct(JBL_ID, "JBL Tune 770NC", merchant_id=MERCHANT_2)
    
    # Query for JBL which belongs to Merchant 2
    res = resolve_product("JBL", [p1, p2], [p1, p2, p3])
    assert res.status == "CROSS_MERCHANT"
    assert res.product is None
    assert "isn't available from this merchant" in res.message


def test_9_no_match_query_returns_clarification():
    p1 = MockProduct(SHIRT_ID, "Audit Test Shirt", merchant_id=MERCHANT_1)
    p2 = MockProduct(MOUSE_ID, "Wireless Mouse", merchant_id=MERCHANT_1)
    
    res = resolve_product("mechanical keyboard xyz", [p1, p2], [p1, p2])
    assert res.status == "NOT_FOUND"
    assert res.product is None
    assert "clarify" in res.message.lower() or "no matching" in res.message.lower()


def test_10_ambiguous_results_require_clarification():
    p1 = MockProduct("1", "Audit Test Shirt", "Casual shirt", merchant_id=MERCHANT_1)
    p2 = MockProduct("2", "Formal Business Shirt", "Formal shirt", merchant_id=MERCHANT_1)
    
    res = resolve_product("shirt", [p1, p2], [p1, p2])
    assert res.status == "AMBIGUOUS"
    assert res.product is None
    assert len(res.candidates) == 2
    assert "multiple" in res.message.lower()


def test_11_exact_match_takes_precedence_over_ambiguity():
    p1 = MockProduct("1", "Audit Test Shirt", "Casual shirt", merchant_id=MERCHANT_1)
    p2 = MockProduct("2", "Formal Business Shirt", "Formal shirt", merchant_id=MERCHANT_1)
    
    res = resolve_product("Audit Test Shirt", [p1, p2], [p1, p2])
    assert res.status == "RESOLVED"
    assert res.method == "EXACT"
    assert res.product.id == "1"


# ============================================================
# INTEGRATION TESTS (12 - 20)
# ============================================================

def test_12_bundle_flow_uses_resolved_product():
    # Start negotiation on Wireless Mouse, add "t shirts"
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "t shirts",
        "quantity": 1
    })
    nid = start(client, MOUSE_ID)
    
    r = chat(client, nid, "Can I get a bundle discount? Add t shirts.")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "BUNDLE_OFFER"
    assert data["bundle_price"] == "2125.00"
    assert data["counter_price"] == "2125.00"
    assert data["savings"] == "375.00"
    assert data["discount_percent"] == "15.00"


def test_13_bundle_price_remains_deterministic():
    # Mouse (1500) + Shirt (1000) = 2500, max discount 15% -> 2125.00
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "shirt",
        "quantity": 1
    })
    nid = start(client, MOUSE_ID)
    
    r = chat(client, nid, "Add the shirt.")
    data = r.json()
    assert data["bundle_price"] == "2125.00"
    # Never altered by LLM text


def test_14_llm_cannot_override_resolved_product_id():
    # Audit log verifies the product resolved by backend
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "tee",
        "quantity": 1
    })
    nid = start(client, MOUSE_ID)
    chat(client, nid, "Add the tee.")

    db = SessionLocal()
    try:
        event = (
            db.query(AuditEvent)
            .filter(
                AuditEvent.negotiation_id == nid,
                AuditEvent.event_type == "PRODUCT_RESOLUTION"
            )
            .first()
        )
        assert event is not None
        assert event.payload["resolved_product_id"] == SHIRT_ID
        assert event.payload["resolved_product_name"] == "Audit Test Shirt"
    finally:
        db.close()


def test_15_llm_cannot_override_bundle_price():
    # Narration attempts to say ₹1800, but authoritative response has ₹2125.00
    client = make_client(
        intent_data={"intent": "BUNDLE_REQUEST", "product_name": "shirt", "quantity": 1},
        narration=lambda **_: "I will give you both for ₹1800."
    )
    nid = start(client, MOUSE_ID)
    r = chat(client, nid, "Add shirt.")
    data = r.json()
    assert data["bundle_price"] == "2125.00"
    assert data["counter_price"] == "2125.00"


def test_16_accepted_negotiation_response_contains_unit_price_and_total():
    client = make_client()
    nid = start(client, MOUSE_ID, quantity=2)
    
    # Accept price ₹2550 for 2 units
    r = respond(client, nid, buyer_price=2550.00, quantity=2, product_id=MOUSE_ID)
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ACCEPT"
    assert data["quantity"] == 2
    assert data["unit_price"] == "1275.00"
    assert data["total_amount"] == "2550.00"


def test_17_chat_accepted_response_contains_unit_price_and_total():
    client = make_client({
        "intent": "PRICE_OFFER",
        "buyer_price": 2700.00,
        "quantity": 3
    })
    nid = start(client, SHIRT_ID, quantity=3)
    
    r = chat(client, nid, "I'll buy 3 shirts for ₹2700.")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ACCEPT"
    assert data["quantity"] == 3
    assert data["unit_price"] == "900.00"
    assert data["total_amount"] == "2700.00"


def test_18_rejected_negotiation_cannot_be_chatted_with():
    client = make_client()
    nid = start(client, MOUSE_ID)
    
    client.post(f"/api/v1/negotiations/{nid}/reject")
    r = chat(client, nid, "Hello?")
    assert r.status_code == 409
    detail = r.json()["detail"].lower()
    assert "completed" in detail or "rejected" in detail


def test_19_cancelled_negotiation_cannot_be_chatted_with():
    client = make_client()
    nid = start(client, MOUSE_ID)
    
    client.post(f"/api/v1/negotiations/{nid}/cancel")
    r = chat(client, nid, "Hello?")
    assert r.status_code == 409
    detail = r.json()["detail"].lower()
    assert "completed" in detail or "cancelled" in detail



def test_20_product_resolution_audit_event_is_recorded():
    client = make_client({
        "intent": "BUNDLE_REQUEST",
        "product_name": "t-shirts",
        "quantity": 1
    })
    nid = start(client, MOUSE_ID)
    chat(client, nid, "Add t-shirts.")

    db = SessionLocal()
    try:
        events = (
            db.query(AuditEvent)
            .filter(
                AuditEvent.negotiation_id == nid,
                AuditEvent.event_type == "PRODUCT_RESOLUTION"
            )
            .all()
        )
        assert len(events) >= 1
        payload = events[-1].payload
        assert payload["query"] == "t-shirts"
        assert payload["status"] == "RESOLVED"
        assert payload["resolved_product_name"] == "Audit Test Shirt"
        assert "method" in payload
    finally:
        db.close()
