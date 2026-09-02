"""Phase 6C quantity-aware negotiation regression checks.

Runs against the application and the existing local fixtures without calling an
external LLM.  Intent and narration are stubbed only at the AI boundary; the
API, inventory checks, audits, and deterministic pricing engine are real.
"""

from decimal import Decimal

from fastapi.testclient import TestClient

import app.api.negotiations as negotiation_api
from app.main import app
from app.services.conversation_service import _enforce_deterministic_prices


SHIRT_ID = "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1"
JBL_ID = "1a2f0ea3-e92d-4170-b39f-aa43d07207d0"


def intent(intent, buyer_price=None, quantity=None, product_name=None):
    return {
        "intent": intent,
        "buyer_price": buyer_price,
        "quantity": quantity,
        "product_name": product_name,
    }


def make_client(intent_data, narration=None):
    negotiation_api.extract_buyer_intent = lambda **_: intent_data
    negotiation_api.generate_negotiation_message = (
        narration or (lambda **policy_args: f"Decision: {policy_args['policy_output']['decision']}")
    )
    return TestClient(app)


def start(client, product_id=SHIRT_ID):
    response = client.post(
        "/api/v1/negotiations/start",
        json={"product_id": product_id, "quantity": 1},
    )
    assert response.status_code == 200, response.text
    return response.json()["negotiation_id"]


def chat(client, negotiation_id, message):
    response = client.post(
        f"/api/v1/negotiations/{negotiation_id}/chat",
        json={"message": message},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_quantity_request_three_units():
    client = make_client(intent("QUANTITY_REQUEST", quantity=3, product_name="shirt"))
    data = chat(client, start(client), "I want 3 shirts.")
    assert data["quantity"] == 3
    assert data["status"] == "CONVERSATION"


def test_quantity_request_word_quantity():
    client = make_client(intent("QUANTITY_REQUEST", quantity=2, product_name="shirt"))
    data = chat(client, start(client), "I need two shirts.")
    assert data["quantity"] == 2


def test_total_price_offer_for_three_units():
    client = make_client(intent("PRICE_OFFER", buyer_price=2500, quantity=3))
    data = chat(client, start(client), "I'll buy 3 shirts for ₹2500.")
    assert data["quantity"] == 3
    assert data["buyer_price"] == "2500.00"
    assert data["original_total"] == "3000.00"
    assert data["status"] == "COUNTER"
    assert data["counter_price"] == "2550.00"


def test_zero_quantity_is_rejected_before_pricing():
    client = make_client(intent("QUANTITY_REQUEST", quantity=0))
    data = chat(client, start(client), "I want 0 shirts.")
    assert data["status"] == "REJECT"
    assert "greater than zero" in data["message"]


def test_inventory_shortage_is_rejected_and_audited():
    client = make_client(intent("QUANTITY_REQUEST", quantity=100))
    negotiation_id = start(client)
    data = chat(client, negotiation_id, "I want 100 shirts.")
    assert data["status"] == "REJECT"
    assert "available" in data["message"]
    audit = client.get(f"/api/v1/negotiations/{negotiation_id}/audit").json()
    check = [event for event in audit["events"] if event["event_type"] == "INVENTORY_CHECK"][-1]
    assert check["payload"]["requested_quantity"] == 100
    assert check["payload"]["passed"] is False


def test_valid_quantity_offer_is_accepted():
    client = make_client(intent("PRICE_OFFER", buyer_price=2700, quantity=3))
    data = chat(client, start(client), "I'll buy 3 shirts for ₹2700.")
    assert data["status"] == "ACCEPT"
    assert data["original_total"] == "3000.00"


def test_discount_floor_generates_counter_for_quantity():
    client = make_client(intent("PRICE_OFFER", buyer_price=2000, quantity=3))
    data = chat(client, start(client), "I'll buy 3 shirts for ₹2000.")
    assert data["status"] == "COUNTER"
    assert data["counter_price"] == "2550.00"


def test_margin_floor_is_applied_to_totals():
    from app.services.negotiation_service import generate_counter_offer

    result = generate_counter_offer(
        original_price=Decimal("300"),
        cost_price=Decimal("270"),
        buyer_price=Decimal("250"),
        max_discount_percent=Decimal("99"),
        min_margin_percent=Decimal("20"),
        max_order_value=Decimal("1000"),
    )
    assert result["status"] == "COUNTER"
    assert result["counter_price"] == Decimal("337.50")


def test_max_order_value_rejects_quantity_total():
    client = make_client(intent("PRICE_OFFER", buyer_price=10000, quantity=12))
    data = chat(client, start(client), "I'll buy 12 shirts for ₹10000.")
    assert data["status"] == "REJECT"
    assert data["original_total"] == "12000.00"


def test_jbl_counter_regression():
    client = make_client(intent("PRICE_OFFER", buyer_price=4200, quantity=None))
    data = chat(client, start(client, JBL_ID), "My price offer is 4200.")
    assert data["status"] == "COUNTER"
    assert data["counter_price"] == "4634.15"


def test_jbl_accept_regression():
    client = make_client(intent("PRICE_OFFER", buyer_price=4634.15, quantity=None))
    data = chat(client, start(client, JBL_ID), "My price offer is 4634.15.")
    assert data["status"] == "ACCEPT"


def test_bundle_regression():
    client = make_client(intent("BUNDLE_REQUEST", product_name="mouse", quantity=None))
    data = chat(client, start(client), "Add the mouse.")
    # Phase 8A: bundle engine generates BUNDLE_OFFER (not auto-accepted)
    assert data["status"] in ["BUNDLE_OFFER", "ACCEPT"]
    assert data["bundle_price"] == "2125.00"


def test_llm_cannot_replace_deterministic_counter_price():
    message = _enforce_deterministic_prices(
        "I can offer all 3 shirts for ₹2600.",
        {"decision": "COUNTER", "counter_price": "2700.00", "quantity": 3},
    )
    assert "₹2700.00" in message
    assert "₹2600" not in message


def test_quantity_persistence_across_turns():
    # Turn 1: Quantity request for 3 units
    negotiation_api.extract_buyer_intent = lambda **_: intent("QUANTITY_REQUEST", quantity=3, product_name="shirt")
    negotiation_api.generate_negotiation_message = lambda **policy_args: "Sure. I can check pricing for 3 units."
    client = TestClient(app)
    nid = start(client, SHIRT_ID)
    data1 = chat(client, nid, "I want 3 shirts.")
    assert data1["quantity"] == 3
    assert data1["status"] == "CONVERSATION"

    # Turn 2: Buyer follows up with price offer without repeating quantity
    negotiation_api.extract_buyer_intent = lambda **_: intent("PRICE_OFFER", buyer_price=2500, quantity=None)
    data2 = chat(client, nid, "Can you do ₹2500?")
    # Must preserve effective_quantity = 3 from previous turn
    assert data2["quantity"] == 3
    assert data2["original_total"] == "3000.00"
    assert data2["status"] == "COUNTER"
    assert data2["counter_price"] == "2550.00"

    # Turn 3: Buyer accepts the counter offer
    respond_resp = client.post(
        f"/api/v1/negotiations/{nid}/respond",
        json={
            "product_id": SHIRT_ID,
            "buyer_price": 2550.00,
            "quantity": 3,
            "message": "I accept ₹2550.00 for all 3."
        }
    )
    assert respond_resp.status_code == 200, respond_resp.text
    respond_data = respond_resp.json()
    assert respond_data["status"] == "ACCEPT"
    assert respond_data["quantity"] == 3
    assert respond_data["original_total"] == "3000.00"

    # Turn 4: Create order and verify total amount and unit price
    order_resp = client.post(
        "/api/v1/orders/",
        json={
            "negotiation_id": nid,
            "quantity": 3
        }
    )
    assert order_resp.status_code == 200, order_resp.text
    order_data = order_resp.json()
    assert order_data["quantity"] == 3
    assert order_data["total_amount"] == "2550.00"
    assert order_data["unit_price"] == "850.00"

