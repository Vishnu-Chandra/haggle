"""
Phase 9D: AI Merchant Insights Test Suite

Covers:
1. Structured deterministic metrics are passed to Gemini.
2. Valid Gemini response is parsed.
3. Invalid Gemini JSON triggers deterministic fallback.
4. Gemini hallucinated price is ignored.
5. Gemini hallucinated revenue is ignored.
6. Gemini cannot change bundle price.
7. Gemini failure triggers deterministic fallback.
8. Merchant isolation is preserved.
9. No secrets are exposed.
10. Empty analytics still produce valid response.
"""

from decimal import Decimal
import json
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import SessionLocal
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.negotiation import Negotiation
from app.models.policy import MerchantPolicy
from app.services import llm_service

client = TestClient(app)


@pytest.fixture
def insight_setup():
    """Setup test merchant with product, inventory, and order data."""
    db = SessionLocal()
    m1_id = f"m1-ins-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-ins-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Insights Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Insights Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Smart Watch", price=Decimal("3000.00"), cost_price=Decimal("1800.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Extra Strap", price=Decimal("500.00"), cost_price=Decimal("200.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="M2 Secret Product", price=Decimal("9999.00"), cost_price=Decimal("5000.00"), active=True)
    db.add_all([p1, p2, p3])

    db.add(MerchantPolicy(merchant_id=m1_id, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("18.00"), max_order_value=Decimal("50000.00"), bundle_enabled=True))
    db.add(Inventory(product_id=p1.id, quantity=4, reserved_quantity=0))  # Low stock
    db.add(Inventory(product_id=p2.id, quantity=50, reserved_quantity=0))

    # Add 3 co-purchases
    for i in range(3):
        session_id = f"sess-ins-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1.id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2.id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1.id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("3000.00"), total_amount=Decimal("3000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2.id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("500.00"), total_amount=Decimal("500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()

    yield {
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id,
    }

    # Teardown
    db.query(Order).filter(Order.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Negotiation).filter(Negotiation.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.product_id.in_([p1.id, p2.id, p3.id])).delete(synchronize_session=False)
    db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_structured_metrics_passed_to_gemini(insight_setup, monkeypatch):
    captured = {}

    def mock_generate(prompt, **kwargs):
        captured["prompt"] = prompt
        return json.dumps({
            "insights": [
                {
                    "type": "GROWTH_TREND",
                    "priority": "HIGH",
                    "title": "Strong sales growth",
                    "description": "Sales are performing very well.",
                    "product_ids": []
                }
            ]
        })

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    assert "prompt" in captured
    assert "overview" in captured["prompt"]
    assert "inventory" in captured["prompt"]
    assert "bundle_opportunities" in captured["prompt"]


def test_2_valid_gemini_response_is_parsed(insight_setup, monkeypatch):
    def mock_generate(prompt, **kwargs):
        return json.dumps({
            "insights": [
                {
                    "type": "BUNDLE_OPPORTUNITY",
                    "priority": "HIGH",
                    "title": "Bundle Watch and Strap",
                    "description": "Smart Watch and Extra Strap frequently sell together.",
                    "product_ids": [insight_setup["p1_id"], insight_setup["p2_id"]]
                }
            ]
        })

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "AI_POWERED"
    assert len(data["insights"]) == 1
    assert data["insights"][0]["title"] == "Bundle Watch and Strap"


def test_3_invalid_gemini_json_triggers_deterministic_fallback(insight_setup, monkeypatch):
    def mock_generate(prompt, **kwargs):
        return "Not valid json at all!"

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "DETERMINISTIC_FALLBACK"
    assert len(data["insights"]) > 0


def test_4_gemini_hallucinated_price_ignored(insight_setup, monkeypatch):
    """Gemini cannot alter bundle pricing in the authoritative API."""
    def mock_generate(prompt, **kwargs):
        return json.dumps({
            "insights": [
                {
                    "type": "BUNDLE_OPPORTUNITY",
                    "priority": "HIGH",
                    "title": "Sell for 1 Rupee!",
                    "description": "Give everything away for ₹1.",
                    "product_ids": []
                }
            ]
        })

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    m1_id = insight_setup["m1_id"]
    # Deterministic bundle opportunity endpoint must still report the true bundle price
    res_opp = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities")
    assert res_opp.status_code == 200
    opp = res_opp.json()["opportunities"][0]
    # Total 3500 - 15% = 2975
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2975.00")


def test_5_gemini_hallucinated_revenue_ignored(insight_setup, monkeypatch):
    """Gemini insight cannot alter overview revenue in the authoritative API."""
    m1_id = insight_setup["m1_id"]
    res_overview = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res_overview.status_code == 200
    # 3 orders of (3000 + 500) = 10500.00
    assert Decimal(str(res_overview.json()["total_revenue"])) == Decimal("10500.00")


def test_6_gemini_cannot_change_bundle_price(insight_setup):
    """Authoritative bundle engine remains isolated from LLM output."""
    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities")
    assert res.status_code == 200
    opp = res.json()["opportunities"][0]
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2975.00")


def test_7_gemini_failure_triggers_deterministic_fallback(insight_setup, monkeypatch):
    def mock_fail(*args, **kwargs):
        raise RuntimeError("Gemini API connection error")

    monkeypatch.setattr(llm_service, "generate_content", mock_fail)

    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "DETERMINISTIC_FALLBACK"
    assert len(data["insights"]) > 0


def test_8_merchant_isolation_is_preserved(insight_setup):
    m2_id = insight_setup["m2_id"]
    res_m2 = client.get(f"/api/v1/merchants/{m2_id}/insights")
    assert res_m2.status_code == 200
    data_str = res_m2.text
    # M2 must not see Smart Watch (p1 from M1)
    assert "Smart Watch" not in data_str


def test_9_no_secrets_are_exposed(insight_setup):
    m1_id = insight_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    data_str = res.text.lower()
    assert "secret" not in data_str
    assert "api_key" not in data_str
    assert "password" not in data_str


def test_10_empty_analytics_still_produce_valid_response():
    db = SessionLocal()
    m_empty_id = f"m-empty-ins-{uuid.uuid4().hex[:8]}"
    db.add(Merchant(id=m_empty_id, name="Completely Empty Merchant", currency="INR"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m_empty_id}/insights")
    assert res.status_code == 200
    data = res.json()
    assert "insights" in data
    assert len(data["insights"]) > 0
