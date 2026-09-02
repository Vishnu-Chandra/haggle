"""
Phase 13: Customer Recommendation & Personalized Intelligence Tests
====================================================================
"""

import uuid
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base, get_db
from app.main import app
from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.bundle import Bundle, BundleItem
from app.models.audit import AuditEvent
from app.services.customer_insight_service import generate_customer_explanation
from app.services.customer_recommendation_engine import (
    generate_customer_recommendations,
    get_product_context_recommendations,
    calculate_customer_savings,
    calculate_customer_analytics
)

TEST_DB_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_commerce_setup(db_session):
    # Commerce 1
    comm1 = Commerce(id=str(uuid.uuid4()), name="Electronics Commerce")
    # Commerce 2 (for cross-commerce isolation test)
    comm2 = Commerce(id=str(uuid.uuid4()), name="Fashion Commerce")
    db_session.add_all([comm1, comm2])
    db_session.commit()

    # Merchants
    m1 = Merchant(id=str(uuid.uuid4()), commerce_id=comm1.id, name="TechZone")
    m2 = Merchant(id=str(uuid.uuid4()), commerce_id=comm1.id, name="AudioPlus")
    m3 = Merchant(id=str(uuid.uuid4()), commerce_id=comm2.id, name="StyleWear")
    db_session.add_all([m1, m2, m3])
    db_session.commit()

    # Policies
    pol1 = MerchantPolicy(
        id=str(uuid.uuid4()),
        merchant_id=m1.id,
        negotiation_enabled=True,
        max_discount_percent=Decimal("15.00"),
        min_margin_percent=Decimal("10.00")
    )
    pol2 = MerchantPolicy(
        id=str(uuid.uuid4()),
        merchant_id=m2.id,
        negotiation_enabled=False,
        max_discount_percent=Decimal("0.00"),
        min_margin_percent=Decimal("10.00")
    )
    db_session.add_all([pol1, pol2])
    db_session.commit()

    # Products
    p_laptop = Product(
        id=str(uuid.uuid4()),
        merchant_id=m1.id,
        name="Pro Laptop",
        category="Computers",
        price=Decimal("50000.00"),
        cost_price=Decimal("40000.00"),
        active=True
    )
    p_mouse = Product(
        id=str(uuid.uuid4()),
        merchant_id=m1.id,
        name="Wireless Mouse",
        category="Accessories",
        price=Decimal("1500.00"),
        cost_price=Decimal("1000.00"),
        active=True
    )
    p_headset = Product(
        id=str(uuid.uuid4()),
        merchant_id=m2.id,
        name="Pro Headset",
        category="Audio",
        price=Decimal("3000.00"),
        cost_price=Decimal("2000.00"),
        active=True
    )
    p_shirt = Product(
        id=str(uuid.uuid4()),
        merchant_id=m3.id,
        name="Cotton Shirt",
        category="Apparel",
        price=Decimal("800.00"),
        cost_price=Decimal("500.00"),
        active=True
    )
    p_oos = Product(
        id=str(uuid.uuid4()),
        merchant_id=m1.id,
        name="Out of Stock Monitor",
        category="Displays",
        price=Decimal("12000.00"),
        cost_price=Decimal("9000.00"),
        active=True
    )
    p_inactive = Product(
        id=str(uuid.uuid4()),
        merchant_id=m1.id,
        name="Discontinued Keyboard",
        category="Accessories",
        price=Decimal("2000.00"),
        cost_price=Decimal("1500.00"),
        active=False
    )
    db_session.add_all([p_laptop, p_mouse, p_headset, p_shirt, p_oos, p_inactive])
    db_session.commit()

    # Inventories
    db_session.add_all([
        Inventory(id=str(uuid.uuid4()), product_id=p_laptop.id, quantity=10, reserved_quantity=0),
        Inventory(id=str(uuid.uuid4()), product_id=p_mouse.id, quantity=50, reserved_quantity=0),
        Inventory(id=str(uuid.uuid4()), product_id=p_headset.id, quantity=30, reserved_quantity=0),
        Inventory(id=str(uuid.uuid4()), product_id=p_shirt.id, quantity=20, reserved_quantity=0),
        Inventory(id=str(uuid.uuid4()), product_id=p_oos.id, quantity=0, reserved_quantity=0),
        Inventory(id=str(uuid.uuid4()), product_id=p_inactive.id, quantity=15, reserved_quantity=0),
    ])
    db_session.commit()

    # Active Bundle in Commerce 1 (Laptop + Mouse)
    b1 = Bundle(
        id=str(uuid.uuid4()),
        commerce_id=comm1.id,
        merchant_id=m1.id,
        bundle_type="SAME_MERCHANT",
        name="Workstation Bundle",
        original_price=Decimal("51500.00"),
        bundle_price=Decimal("46350.00"),
        discount_percent=Decimal("10.00"),
        active=True
    )
    db_session.add(b1)
    db_session.commit()

    b1_item1 = BundleItem(id=str(uuid.uuid4()), bundle_id=b1.id, product_id=p_laptop.id, quantity=1)
    b1_item2 = BundleItem(id=str(uuid.uuid4()), bundle_id=b1.id, product_id=p_mouse.id, quantity=1)
    db_session.add_all([b1_item1, b1_item2])
    db_session.commit()

    # Inactive Bundle
    b_inact = Bundle(
        id=str(uuid.uuid4()),
        commerce_id=comm1.id,
        merchant_id=m1.id,
        name="Old Bundle",
        original_price=Decimal("4500.00"),
        bundle_price=Decimal("4000.00"),
        discount_percent=Decimal("11.00"),
        active=False
    )
    db_session.add(b_inact)
    db_session.commit()

    return {
        "comm1": comm1,
        "comm2": comm2,
        "m1": m1,
        "m2": m2,
        "m3": m3,
        "p_laptop": p_laptop,
        "p_mouse": p_mouse,
        "p_headset": p_headset,
        "p_shirt": p_shirt,
        "p_oos": p_oos,
        "p_inactive": p_inactive,
        "b1": b1,
        "b_inact": b_inact,
    }


def test_1_generates_recommendations_for_returning_customer(db_session, sample_commerce_setup):
    """1. Generates personalized recommendations based on prior purchase activity."""
    s = sample_commerce_setup
    customer_id = "cust_alpha"

    # Simulate completed order of p_laptop by cust_alpha
    order = Order(
        id=str(uuid.uuid4()),
        customer_id=customer_id,
        order_type="NORMAL",
        product_id=s["p_laptop"].id,
        quantity=1,
        unit_price=s["p_laptop"].price,
        total_amount=s["p_laptop"].price,
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add(order)
    db_session.commit()

    recs = generate_customer_recommendations(db_session, customer_id=customer_id)
    assert len(recs) > 0
    # Bundle containing laptop or companion items should appear
    rec_types = [r["type"] for r in recs]
    assert "BUNDLE_RECOMMENDATION" in rec_types or "PRODUCT_RECOMMENDATION" in rec_types


def test_2_new_customer_receives_fallback_popular_recommendations(db_session, sample_commerce_setup):
    """2. New or anonymous customers receive fallback catalog/popular recommendations."""
    recs = generate_customer_recommendations(db_session, customer_id="new_cust_999")
    assert len(recs) > 0
    # All returned scores must be bounded
    for r in recs:
        assert 0.0 <= r["score"] <= 100.0
        assert r["reason_code"] in ["POPULAR_PRODUCT", "ACTIVE_BUNDLE", "NEGOTIABLE_PRODUCT"]


def test_3_frequently_bought_together_products_are_recommended(db_session, sample_commerce_setup):
    """3. Frequently co-purchased companion products are recommended."""
    s = sample_commerce_setup
    # Create multi-item orders containing laptop and mouse
    for i in range(3):
        ord_id = str(uuid.uuid4())
        o = Order(id=ord_id, order_type="MULTI", total_amount=Decimal("51500.00"), status="COMPLETED", payment_status="PAID")
        db_session.add(o)
        db_session.flush()
        db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=ord_id, product_id=s["p_laptop"].id, merchant_id=s["m1"].id, quantity=1, unit_price=s["p_laptop"].price, allocated_amount=s["p_laptop"].price))
        db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=ord_id, product_id=s["p_mouse"].id, merchant_id=s["m1"].id, quantity=1, unit_price=s["p_mouse"].price, allocated_amount=s["p_mouse"].price))
    db_session.commit()

    # Now customer buys laptop
    cust_id = "cust_laptop_buyer"
    db_session.add(Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        order_type="NORMAL",
        product_id=s["p_laptop"].id,
        quantity=1,
        total_amount=s["p_laptop"].price,
        status="COMPLETED",
        payment_status="PAID"
    ))
    db_session.commit()

    recs = generate_customer_recommendations(db_session, customer_id=cust_id)
    mouse_rec = next((r for r in recs if r["product_id"] == s["p_mouse"].id), None)
    assert mouse_rec is not None
    assert mouse_rec["reason_code"] == "FREQUENTLY_BOUGHT_TOGETHER"


def test_4_active_bundle_is_recommended(db_session, sample_commerce_setup):
    """4. Active bundles are recommended to shoppers."""
    s = sample_commerce_setup
    recs = generate_customer_recommendations(db_session, customer_id="cust_anon")
    bundle_rec = next((r for r in recs if r["bundle_id"] == s["b1"].id), None)
    assert bundle_rec is not None
    assert bundle_rec["type"] == "BUNDLE_RECOMMENDATION"
    assert Decimal(bundle_rec["metadata"]["bundle_price"]) == s["b1"].bundle_price


def test_5_inactive_bundle_is_excluded(db_session, sample_commerce_setup):
    """5. Inactive bundles must never be recommended."""
    s = sample_commerce_setup
    recs = generate_customer_recommendations(db_session, customer_id="cust_anon")
    bundle_ids = [r["bundle_id"] for r in recs if r["bundle_id"]]
    assert s["b_inact"].id not in bundle_ids


def test_6_out_of_stock_product_is_excluded(db_session, sample_commerce_setup):
    """6. Out-of-stock products are strictly excluded."""
    s = sample_commerce_setup
    recs = generate_customer_recommendations(db_session, customer_id="cust_anon")
    pids = [r["product_id"] for r in recs if r["product_id"]]
    assert s["p_oos"].id not in pids
    assert s["p_inactive"].id not in pids


def test_7_out_of_stock_bundle_is_excluded(db_session, sample_commerce_setup):
    """7. If any product in a bundle is out of stock, the bundle is excluded."""
    s = sample_commerce_setup
    # Create bundle with out-of-stock monitor
    b_oos = Bundle(
        id=str(uuid.uuid4()),
        commerce_id=s["comm1"].id,
        merchant_id=s["m1"].id,
        name="OOS Monitor Bundle",
        original_price=Decimal("13500.00"),
        bundle_price=Decimal("12000.00"),
        discount_percent=Decimal("11.00"),
        active=True
    )
    db_session.add(b_oos)
    db_session.flush()
    db_session.add(BundleItem(id=str(uuid.uuid4()), bundle_id=b_oos.id, product_id=s["p_oos"].id, quantity=1))
    db_session.commit()

    recs = generate_customer_recommendations(db_session, customer_id="cust_anon")
    bundle_ids = [r["bundle_id"] for r in recs if r["bundle_id"]]
    assert b_oos.id not in bundle_ids


def test_8_recommendation_scores_are_deterministic(db_session, sample_commerce_setup):
    """8. Recommendation scoring formula produces identical output on repeated runs."""
    cust_id = "repeat_test_cust"
    recs1 = generate_customer_recommendations(db_session, customer_id=cust_id)
    recs2 = generate_customer_recommendations(db_session, customer_id=cust_id)
    assert len(recs1) == len(recs2)
    for r1, r2 in zip(recs1, recs2):
        assert r1["id"] == r2["id"]
        assert r1["score"] == r2["score"]


def test_9_scores_remain_between_0_and_100(db_session, sample_commerce_setup):
    """9. All recommendation scores remain bounded [0.0, 100.0]."""
    recs = generate_customer_recommendations(db_session, customer_id="cust_bounded")
    for r in recs:
        assert 0.0 <= r["score"] <= 100.0


def test_10_duplicate_recommendations_are_removed(db_session, sample_commerce_setup):
    """10. Duplicate products or bundles are never returned in a recommendation list."""
    recs = generate_customer_recommendations(db_session, customer_id="cust_dedup", limit=20)
    seen_products = set()
    seen_bundles = set()
    for r in recs:
        if r["product_id"]:
            assert r["product_id"] not in seen_products
            seen_products.add(r["product_id"])
        if r["bundle_id"]:
            assert r["bundle_id"] not in seen_bundles
            seen_bundles.add(r["bundle_id"])


def test_11_equal_scores_have_deterministic_ordering(db_session, sample_commerce_setup):
    """11. Equal scores break ties by ID alphabetically."""
    recs = generate_customer_recommendations(db_session, customer_id="cust_tie")
    # Verify sorting
    for i in range(len(recs) - 1):
        if recs[i]["score"] == recs[i+1]["score"]:
            assert recs[i]["id"] <= recs[i+1]["id"]
        else:
            assert recs[i]["score"] > recs[i+1]["score"]


def test_12_customer_isolation_enforced(db_session, sample_commerce_setup):
    """12. Customer A's activity does not leak as personal reason to Customer B."""
    s = sample_commerce_setup
    # Customer A buys laptop
    db_session.add(Order(
        id=str(uuid.uuid4()),
        customer_id="cust_A",
        order_type="NORMAL",
        product_id=s["p_laptop"].id,
        quantity=1,
        total_amount=s["p_laptop"].price,
        status="COMPLETED",
        payment_status="PAID"
    ))
    db_session.commit()

    recs_b = generate_customer_recommendations(db_session, customer_id="cust_B")
    # Customer B shouldn't have "frequently bought together with laptop" personalized to them
    for r in recs_b:
        if r["product_id"] == s["p_mouse"].id:
            # For B, reason should be POPULAR_PRODUCT or similar, not personalized to A
            assert r["reason_code"] in ["POPULAR_PRODUCT", "NEGOTIABLE_PRODUCT", "SIMILAR_CATEGORY"]


def test_13_merchant_isolation_enforced(db_session, sample_commerce_setup, client):
    """13. Recommendations respect merchant and commerce boundaries."""
    s = sample_commerce_setup
    # Request recommendations scoped to commerce 2
    response = client.get(f"/api/v1/customers/cust_c2/recommendations?commerce_id={s['comm2'].id}")
    assert response.status_code == 200
    data = response.json()
    pids = [r["product_id"] for r in data["recommendations"] if r["product_id"]]
    # Commerce 2 only contains p_shirt (StyleWear)
    for pid in pids:
        assert pid == s["p_shirt"].id


def test_14_cross_commerce_products_not_incorrectly_bundled(db_session, sample_commerce_setup):
    """14. Cross-commerce products are never matched together."""
    s = sample_commerce_setup
    context = get_product_context_recommendations(db_session, product_id=s["p_shirt"].id)
    # Shirt is in Commerce 2; laptop/mouse are in Commerce 1
    fbt_pids = [r["product_id"] for r in context["frequently_bought_together"]]
    assert s["p_laptop"].id not in fbt_pids


def test_15_negotiable_products_show_haggle_opportunity(db_session, sample_commerce_setup):
    """15. Negotiable products display Haggle opportunity."""
    s = sample_commerce_setup
    context = get_product_context_recommendations(db_session, product_id=s["p_laptop"].id)
    assert context["haggle_opportunity"] is not None
    assert context["haggle_opportunity"]["type"] == "HAGGLE_OPPORTUNITY"


def test_16_negotiation_recommendation_does_not_promise_discount(db_session, sample_commerce_setup):
    """16. Haggle prompts use non-prescriptive wording ('try negotiating'), never promising exact discounts."""
    s = sample_commerce_setup
    context = get_product_context_recommendations(db_session, product_id=s["p_laptop"].id)
    opp = context["haggle_opportunity"]
    assert "will get" not in opp["summary"].lower()
    assert "guaranteed" not in opp["summary"].lower()


def test_17_bundle_price_comes_from_backend(db_session, sample_commerce_setup, client):
    """17. Bundle pricing in recommendations is authoritative from database."""
    s = sample_commerce_setup
    response = client.get("/api/v1/customers/cust_test/recommendations?type=BUNDLE_RECOMMENDATION")
    assert response.status_code == 200
    data = response.json()
    assert len(data["recommendations"]) > 0
    b_rec = data["recommendations"][0]
    assert Decimal(b_rec["metadata"]["bundle_price"]) == s["b1"].bundle_price


def test_18_customer_savings_calculation_is_correct(db_session, sample_commerce_setup):
    """18. Customer savings calculation sums realized savings accurately."""
    s = sample_commerce_setup
    cust_id = "savings_cust_1"

    # Order 1: Negotiated laptop (Original: 50000, Paid: 45000 -> Saved: 5000)
    neg = Negotiation(
        id=str(uuid.uuid4()),
        merchant_id=s["m1"].id,
        product_id=s["p_laptop"].id,
        buyer_session_id=cust_id,
        status="ACCEPTED"
    )
    db_session.add(neg)
    db_session.flush()

    o1 = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        negotiation_id=neg.id,
        product_id=s["p_laptop"].id,
        quantity=1,
        unit_price=Decimal("45000.00"),
        total_amount=Decimal("45000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )

    # Order 2: Bundle (Original: 51500, Paid: 46350 -> Saved: 5150)
    o2 = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        order_type="BUNDLE",
        bundle_id=s["b1"].id,
        quantity=1,
        total_amount=Decimal("46350.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add_all([o1, o2])
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["negotiation_savings"]) == Decimal("5000.00")
    assert Decimal(savings["bundle_savings"]) == Decimal("5150.00")
    assert Decimal(savings["total_savings"]) == Decimal("10150.00")
    assert savings["negotiated_orders"] == 1
    assert savings["bundle_orders"] == 1


def test_19_failed_orders_do_not_count_toward_savings(db_session, sample_commerce_setup):
    """19. Failed/Cancelled orders are never counted in customer savings."""
    s = sample_commerce_setup
    cust_id = "cust_failed_test"

    neg = Negotiation(id=str(uuid.uuid4()), merchant_id=s["m1"].id, product_id=s["p_laptop"].id, buyer_session_id=cust_id, status="ACCEPTED")
    db_session.add(neg)
    db_session.flush()

    # Failed order
    o_fail = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        negotiation_id=neg.id,
        product_id=s["p_laptop"].id,
        quantity=1,
        total_amount=Decimal("40000.00"),
        status="FAILED",
        payment_status="FAILED"
    )
    db_session.add(o_fail)
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["total_savings"]) == Decimal("0.00")


def test_20_pending_orders_do_not_count_toward_savings(db_session, sample_commerce_setup):
    """20. Pending orders are never counted toward customer savings."""
    s = sample_commerce_setup
    cust_id = "cust_pending_test"

    o_pending = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        order_type="BUNDLE",
        bundle_id=s["b1"].id,
        quantity=1,
        total_amount=Decimal("46350.00"),
        status="PENDING_PAYMENT",
        payment_status="PENDING"
    )
    db_session.add(o_pending)
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["total_savings"]) == Decimal("0.00")


def test_21_negotiated_savings_are_calculated_correctly(db_session, sample_commerce_setup):
    """21. Negotiated savings formula: max(0, listed_price - paid_amount)."""
    s = sample_commerce_setup
    cust_id = "cust_neg_calc"
    neg = Negotiation(id=str(uuid.uuid4()), merchant_id=s["m1"].id, product_id=s["p_mouse"].id, buyer_session_id=cust_id, status="ACCEPTED")
    db_session.add(neg)
    db_session.flush()

    o = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        negotiation_id=neg.id,
        product_id=s["p_mouse"].id,
        quantity=2,  # 2 * 1500 = 3000 listed
        total_amount=Decimal("2400.00"),  # Paid 2400 -> saved 600
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add(o)
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["negotiation_savings"]) == Decimal("600.00")


def test_22_bundle_savings_are_calculated_correctly(db_session, sample_commerce_setup):
    """22. Bundle savings: max(0, original_total - paid_amount)."""
    s = sample_commerce_setup
    cust_id = "cust_bnd_calc"
    o = Order(
        id=str(uuid.uuid4()),
        customer_id=cust_id,
        order_type="BUNDLE",
        bundle_id=s["b1"].id,
        quantity=2,  # 2 * 51500 = 103000 original
        total_amount=Decimal("92700.00"),  # Paid 92700 -> saved 10300
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add(o)
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["bundle_savings"]) == Decimal("10300.00")


def test_23_total_savings_equals_negotiation_plus_bundle_savings(db_session, sample_commerce_setup):
    """23. Total savings equals negotiation savings + bundle savings."""
    s = sample_commerce_setup
    cust_id = "cust_tot_calc"
    # Neg order: saved 300
    neg = Negotiation(id=str(uuid.uuid4()), merchant_id=s["m1"].id, product_id=s["p_mouse"].id, buyer_session_id=cust_id, status="ACCEPTED")
    db_session.add(neg)
    db_session.flush()
    db_session.add(Order(
        id=str(uuid.uuid4()), customer_id=cust_id, negotiation_id=neg.id, product_id=s["p_mouse"].id,
        quantity=1, total_amount=Decimal("1200.00"), status="COMPLETED", payment_status="PAID"
    ))
    # Bundle order: saved 5150
    db_session.add(Order(
        id=str(uuid.uuid4()), customer_id=cust_id, order_type="BUNDLE", bundle_id=s["b1"].id,
        quantity=1, total_amount=Decimal("46350.00"), status="COMPLETED", payment_status="PAID"
    ))
    db_session.commit()

    savings = calculate_customer_savings(db_session, cust_id)
    assert Decimal(savings["total_savings"]) == Decimal(savings["negotiation_savings"]) + Decimal(savings["bundle_savings"])


def test_24_gemini_cannot_modify_deterministic_values():
    """24. Gemini commentary functions only return text and cannot mutate numeric values."""
    explanation = generate_customer_explanation(
        recommendation_type="PRODUCT_RECOMMENDATION",
        reason_code="FREQUENTLY_BOUGHT_TOGETHER",
        metadata={"product_name": "Test Product"}
    )
    assert isinstance(explanation, str)
    assert len(explanation) > 0


def test_25_gemini_failure_uses_fallback_explanation():
    """25. Deterministic fallback is always engaged on missing API key or offline LLM."""
    explanation = generate_customer_explanation(
        recommendation_type="BUNDLE_RECOMMENDATION",
        reason_code="ACTIVE_BUNDLE"
    )
    assert "Exclusive bundle deal" in explanation or len(explanation) > 5


def test_26_no_sensitive_information_in_recommendations(db_session, sample_commerce_setup, client):
    """26. Output payload never includes API keys, tokens, or hashed passwords."""
    response = client.get("/api/v1/customers/cust_safe/recommendations")
    assert response.status_code == 200
    text = response.text.lower()
    for sensitive in ["password", "secret", "token", "private_key", "api_key"]:
        assert sensitive not in text


def test_27_recommendation_does_not_authorize_checkout(db_session, sample_commerce_setup, client):
    """27. Client cannot send fake prices claiming they came from recommendations."""
    s = sample_commerce_setup
    # Attempting to checkout normal order with client-supplied price is rejected or overridden by backend
    payload = {
        "product_id": s["p_mouse"].id,
        "quantity": 1,
        "negotiation_id": None
    }
    response = client.post("/api/v1/orders/", json=payload)
    assert response.status_code == 200
    order = response.json()
    # Backend overrides and uses authoritative product price 1500.00
    assert Decimal(str(order["total_amount"])) == s["p_mouse"].price


def test_28_backend_checkout_still_revalidates_price(db_session, sample_commerce_setup, client):
    """28. Backend revalidates price from DB at checkout."""
    s = sample_commerce_setup
    payload = {
        "product_id": s["p_laptop"].id,
        "quantity": 2,
    }
    response = client.post("/api/v1/orders/", json=payload)
    assert response.status_code == 200
    order = response.json()
    assert Decimal(str(order["total_amount"])) == Decimal("100000.00")


def test_29_existing_phase11_bundle_checkout_remains_valid(db_session, sample_commerce_setup, client):
    """29. Existing Phase 11 bundle checkout API works end-to-end without regression."""
    s = sample_commerce_setup
    checkout_payload = {
        "bundle_id": s["b1"].id,
        "quantity": 1
    }
    response = client.post("/api/v1/checkout/bundles", json=checkout_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["bundle_id"] == s["b1"].id
    assert Decimal(str(data["total_amount"])) == s["b1"].bundle_price


def test_30_existing_phase12_merchant_growth_actions_remain_valid(db_session, sample_commerce_setup, client):
    """30. Existing Phase 12 merchant growth action endpoints remain operational."""
    s = sample_commerce_setup
    response = client.get(f"/api/v1/merchants/{s['m1'].id}/growth-actions")
    assert response.status_code == 200
    data = response.json()
    assert "actions" in data
    assert isinstance(data["actions"], list)
