"""
AI Token Optimization Test Suite
=================================

Validates:
1. Empty merchant insight: LLM mock call count = 0
2. Same deterministic merchant payload: 1st calls LLM, 2nd hits cache (LLM call count = 1)
3. Changed merchant payload: new LLM call occurs
4. Cache isolation: merchant A and merchant B do not share cached insights
5. Empty customer insight: LLM call count = 0
6. Same customer insight payload: cache hit
7. Different customer: no cross-customer cache leakage
8. max_output_tokens: provider receives configured output-token constraint
9. conversational negotiation: no stale financial/offer replay caused by cache
"""

from decimal import Decimal
import json
import uuid
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import SessionLocal
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.negotiation import Negotiation
from app.models.policy import MerchantPolicy
from app.core.llm_cache import llm_cache
from app.services import llm_service
from app.services.merchant_insight_service import get_merchant_insights
from app.services.customer_insight_service import generate_customer_explanation
from app.services.conversation_service import generate_negotiation_message

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_cache_before_each():
    """Ensure LLM cache is fresh before each test."""
    llm_cache.clear()
    yield
    llm_cache.clear()


@pytest.fixture
def optimization_setup():
    """Setup test merchants with products, inventory, and negotiations."""
    db = SessionLocal()
    m1_id = f"m1-opt-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-opt-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Opt Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Opt Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Smart Watch", price=Decimal("3000.00"), cost_price=Decimal("1800.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Leather Strap", price=Decimal("500.00"), cost_price=Decimal("200.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="Wireless Earbuds", price=Decimal("2000.00"), cost_price=Decimal("1200.00"), active=True)
    db.add_all([p1, p2, p3])

    db.add(MerchantPolicy(merchant_id=m1_id, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("18.00"), max_order_value=Decimal("50000.00"), bundle_enabled=True))
    db.add(MerchantPolicy(merchant_id=m2_id, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("18.00"), max_order_value=Decimal("50000.00"), bundle_enabled=True))
    db.add(Inventory(product_id=p1.id, quantity=4, reserved_quantity=0))
    db.add(Inventory(product_id=p2.id, quantity=50, reserved_quantity=0))
    db.add(Inventory(product_id=p3.id, quantity=5, reserved_quantity=0))

    # Add co-purchases for m1
    for i in range(3):
        session_id = f"sess-opt-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1.id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2.id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])

    db.commit()
    yield {
        "db": db,
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id,
    }
    db.close()


def test_1_empty_merchant_insight_skips_llm():
    """1. Empty merchant insight: LLM mock call count = 0 (deterministic fallback used)."""
    db = SessionLocal()
    empty_merchant_id = f"m-empty-{uuid.uuid4().hex[:8]}"
    db.add(Merchant(id=empty_merchant_id, name="Completely Empty", currency="INR"))
    db.commit()

    mock_generate = MagicMock()
    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        res = get_merchant_insights(db, empty_merchant_id)
        assert mock_generate.call_count == 0
        assert res["source"] == "DETERMINISTIC_FALLBACK"
        assert len(res["insights"]) > 0
    finally:
        llm_service.generate_content = original_generate
        db.close()


def test_2_same_deterministic_merchant_payload_hits_cache(optimization_setup):
    """2. Same deterministic merchant payload: 1st calls LLM, 2nd hits cache (LLM call count = 1)."""
    db = optimization_setup["db"]
    m1_id = optimization_setup["m1_id"]

    mock_generate = MagicMock(return_value=json.dumps({
        "insights": [
            {
                "type": "BUNDLE_OPPORTUNITY",
                "priority": "HIGH",
                "title": "Optimized Watch Bundle",
                "description": "Smart Watch and Strap bundled together increase conversion.",
                "product_ids": [optimization_setup["p1_id"], optimization_setup["p2_id"]],
                "action": "CREATE_BUNDLE"
            }
        ]
    }))

    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        # First call -> misses cache, calls LLM
        res1 = get_merchant_insights(db, m1_id)
        assert mock_generate.call_count == 1
        assert res1["source"] == "AI_POWERED"

        # Second call with identical data -> hits cache, call count remains 1
        res2 = get_merchant_insights(db, m1_id)
        assert mock_generate.call_count == 1
        assert res2["source"] == "AI_POWERED"
        assert res2["insights"][0]["title"] == "Optimized Watch Bundle"
    finally:
        llm_service.generate_content = original_generate


def test_3_changed_merchant_payload_triggers_new_llm_call(optimization_setup):
    """3. Changed merchant payload: new LLM call occurs."""
    db = optimization_setup["db"]
    m1_id = optimization_setup["m1_id"]

    mock_generate = MagicMock(return_value=json.dumps({
        "insights": [
            {
                "type": "GROWTH_TREND",
                "priority": "MEDIUM",
                "title": "Initial Trend",
                "description": "Baseline established.",
                "product_ids": [],
                "action": "VIEW_ANALYTICS"
            }
        ]
    }))

    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        # 1st call
        get_merchant_insights(db, m1_id)
        assert mock_generate.call_count == 1

        # Add another accepted negotiation to change the payload
        new_neg = Negotiation(merchant_id=m1_id, product_id=optimization_setup["p1_id"], buyer_session_id="new-sess-123", status="ACCEPTED")
        db.add(new_neg)
        db.commit()

        # 2nd call -> payload changed -> new LLM call
        get_merchant_insights(db, m1_id)
        assert mock_generate.call_count == 2
    finally:
        llm_service.generate_content = original_generate


def test_4_cache_isolation_between_merchants(optimization_setup):
    """4. Cache isolation: merchant A and merchant B do not share personalized cached insight."""
    db = optimization_setup["db"]
    m1_id = optimization_setup["m1_id"]
    m2_id = optimization_setup["m2_id"]

    mock_generate = MagicMock(side_effect=[
        json.dumps({
            "insights": [{
                "type": "BUNDLE_OPPORTUNITY",
                "priority": "HIGH",
                "title": "Merchant 1 Exclusive Bundle",
                "description": "M1 bundle description.",
                "product_ids": [],
                "action": "CREATE_BUNDLE"
            }]
        }),
        json.dumps({
            "insights": [{
                "type": "INVENTORY_ALERT",
                "priority": "HIGH",
                "title": "Merchant 2 Exclusive Earbuds",
                "description": "M2 restock earbuds.",
                "product_ids": [],
                "action": "VIEW_INVENTORY"
            }]
        })
    ])

    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        res_m1 = get_merchant_insights(db, m1_id)
        assert res_m1["insights"][0]["title"] == "Merchant 1 Exclusive Bundle"
        assert mock_generate.call_count == 1

        res_m2 = get_merchant_insights(db, m2_id)
        assert res_m2["insights"][0]["title"] == "Merchant 2 Exclusive Earbuds"
        assert mock_generate.call_count == 2
    finally:
        llm_service.generate_content = original_generate


def test_5_empty_customer_insight_skips_llm():
    """5. Empty customer insight: LLM call count = 0 (returns deterministic explanation)."""
    mock_generate = MagicMock()
    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        # Calling with no metadata / no savings / generic reason
        explanation = generate_customer_explanation(
            recommendation_type="GENERIC",
            reason_code="POPULAR_PRODUCT",
            metadata=None
        )
        assert mock_generate.call_count == 0
        assert "Trending and highly popular" in explanation
    finally:
        llm_service.generate_content = original_generate


def test_6_same_customer_insight_payload_hits_cache(monkeypatch):
    """6. Same customer insight payload: cache hit."""
    monkeypatch.setattr("app.core.config.settings.GROQ_API_KEY", "dummy_groq_key")
    mock_generate = MagicMock(return_value="Smart Watch pairs perfectly with your past tech purchases.")
    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        metadata = {"customer_id": "cust_101", "product_name": "Smart Watch", "savings": 150}

        # First call -> misses cache, calls LLM
        exp1 = generate_customer_explanation(
            recommendation_type="PRODUCT_RECOMMENDATION",
            reason_code="FREQUENTLY_BOUGHT_TOGETHER",
            metadata=metadata
        )
        assert exp1 == "Smart Watch pairs perfectly with your past tech purchases."
        assert mock_generate.call_count == 1

        # Second call with identical payload -> hits cache, call count remains 1
        exp2 = generate_customer_explanation(
            recommendation_type="PRODUCT_RECOMMENDATION",
            reason_code="FREQUENTLY_BOUGHT_TOGETHER",
            metadata=metadata
        )
        assert exp2 == exp1
        assert mock_generate.call_count == 1
    finally:
        llm_service.generate_content = original_generate


def test_7_different_customer_no_cache_leakage(monkeypatch):
    """7. Different customer: no cross-customer cache leakage."""
    monkeypatch.setattr("app.core.config.settings.GROQ_API_KEY", "dummy_groq_key")
    mock_generate = MagicMock(side_effect=[
        "Personalized recommendation for Customer A based on purchase history.",
        "Personalized recommendation for Customer B with tailored bundle offer."
    ])
    original_generate = llm_service.generate_content
    llm_service.generate_content = mock_generate

    try:
        meta_a = {"customer_id": "cust_A", "product_name": "Product X", "savings": 100}
        meta_b = {"customer_id": "cust_B", "product_name": "Product X", "savings": 100}

        exp_a = generate_customer_explanation(
            recommendation_type="PRODUCT_RECOMMENDATION",
            reason_code="FREQUENTLY_BOUGHT_TOGETHER",
            metadata=meta_a
        )
        assert "Customer A" in exp_a
        assert mock_generate.call_count == 1

        exp_b = generate_customer_explanation(
            recommendation_type="PRODUCT_RECOMMENDATION",
            reason_code="FREQUENTLY_BOUGHT_TOGETHER",
            metadata=meta_b
        )
        assert "Customer B" in exp_b
        assert mock_generate.call_count == 2
    finally:
        llm_service.generate_content = original_generate


def test_8_max_output_tokens_passed_to_provider(monkeypatch):
    """8. max_output_tokens: provider receives configured output-token constraint."""
    captured_kwargs = {}

    def mock_call_gemini(client, prompt, **kwargs):
        captured_kwargs.update(kwargs)
        return "Deterministic response"

    monkeypatch.setattr(llm_service, "_call_gemini", mock_call_gemini)
    monkeypatch.setattr(llm_service, "_gemini_client", MagicMock())
    monkeypatch.setattr(llm_service, "_get_groq_client", lambda: None)

    llm_service.generate_content(prompt="Test prompt", max_output_tokens=150)
    assert captured_kwargs.get("max_output_tokens") == 150


def test_9_conversational_negotiation_no_stale_financial_replay(monkeypatch):
    """9. conversational negotiation: no stale financial/offer replay caused by cache."""
    # Ensure negotiation offers are not cached to prevent stale price replays
    call_count = [0]

    def mock_generate(prompt, **kwargs):
        call_count[0] += 1
        # Generates response mirroring policy price
        return f"We can accept ₹{2500 + call_count[0] * 50} for this order."

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    # First turn
    policy1 = {"buyer_price": 2400, "counter_price": 2550}
    resp1 = generate_negotiation_message("Can I get a discount?", policy1)
    assert "₹2550" in resp1

    # Second turn with different financial counter
    policy2 = {"buyer_price": 2450, "counter_price": 2600}
    resp2 = generate_negotiation_message("How about a bit more?", policy2)
    assert "₹2600" in resp2
    assert call_count[0] == 2  # Proves independent evaluation, no stale offer replay
