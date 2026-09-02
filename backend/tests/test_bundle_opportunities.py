"""
Phase 9D: Bundle Opportunity Detection Test Suite

Covers:
1. Empty merchant returns no opportunities.
2. Single product does not create pair.
3. Two products purchased together create opportunity.
4. Product pair is not duplicated in reverse order.
5. Failed orders are ignored.
6. Pending orders are ignored.
7. Cancelled orders are ignored.
8. Minimum co-purchase threshold is enforced.
9. Merchant isolation is enforced.
10. Bundle price uses deterministic bundle_engine.
11. Bundle discount respects merchant max discount.
12. Bundle margin respects merchant minimum margin.
13. Bundle max order value is respected.
14. Out-of-stock product prevents active recommendation (DEFERRED_OUT_OF_STOCK).
15. Low inventory marks opportunity as deferred (DEFERRED_LOW_INVENTORY).
16. Negotiation demand is incorporated into opportunity classification (STRONG_BUNDLE_OPPORTUNITY).
17. Opportunity score is deterministic.
18. Opportunity score remains between 0 and 100.
19. Quantity-aware orders are handled correctly.
20. Duplicate orders do not inflate co-purchase counts.
21. No negative inventory values are used.
22. No Gemini call is required for deterministic opportunity detection.
"""

from decimal import Decimal
import uuid
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import SessionLocal
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.policy import MerchantPolicy

client = TestClient(app)


@pytest.fixture
def bundle_opp_setup():
    """Setup isolated merchants, products, and policies."""
    db = SessionLocal()
    m1_id = f"m1-opp-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-opp-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Opp Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Opp Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Shirt A", price=Decimal("1000.00"), cost_price=Decimal("600.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Mouse B", price=Decimal("1500.00"), cost_price=Decimal("900.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="Item M2", price=Decimal("2000.00"), cost_price=Decimal("1200.00"), active=True)
    db.add_all([p1, p2, p3])

    pol1 = MerchantPolicy(
        merchant_id=m1_id,
        max_discount_percent=Decimal("15.00"),
        min_margin_percent=Decimal("18.00"),
        max_order_value=Decimal("50000.00"),
        bundle_enabled=True
    )
    db.add(pol1)
    db.commit()

    yield {
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id,
    }

    # Teardown
    db.query(Offer).delete(synchronize_session=False)
    db.query(Order).filter(Order.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Negotiation).filter(Negotiation.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.product_id.in_([p1.id, p2.id, p3.id])).delete(synchronize_session=False)
    db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_empty_merchant_returns_no_opportunities():
    db = SessionLocal()
    m_id = f"m-empty-opp-{uuid.uuid4().hex[:8]}"
    db.add(Merchant(id=m_id, name="Empty Merchant", currency="INR"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m_id}/analytics/bundle-opportunities")
    assert res.status_code == 200
    data = res.json()
    assert data["total_opportunities"] == 0
    assert len(data["opportunities"]) == 0


def test_2_single_product_does_not_create_pair(bundle_opp_setup):
    db = SessionLocal()
    m_id = f"m-single-{uuid.uuid4().hex[:8]}"
    db.add(Merchant(id=m_id, name="Single Product Merchant", currency="INR"))
    p_single = Product(id=f"p-single-{uuid.uuid4().hex[:8]}", merchant_id=m_id, name="Only Product", price=Decimal("1000.00"), cost_price=Decimal("600.00"), active=True)
    db.add(p_single)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m_id}/analytics/bundle-opportunities")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0


def test_3_two_products_purchased_together_create_opportunity(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=50, reserved_quantity=0),
        Inventory(product_id=p2_id, quantity=50, reserved_quantity=0),
    ])

    # 3 co-purchases across 3 buyer sessions
    for i in range(3):
        session_id = f"sess-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()

        o1 = Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID")
        o2 = Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID")
        db.add_all([o1, o2])

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    data = res.json()
    assert data["total_opportunities"] == 1
    opp = data["opportunities"][0]
    assert opp["times_bought_together"] == 3
    assert Decimal(str(opp["original_total"])) == Decimal("2500.00")
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2125.00")


def test_4_product_pair_is_not_duplicated_in_reverse_order(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(4):
        session_id = f"sess-dup-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 1


def test_5_failed_orders_are_ignored(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-fail-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="FAILED", payment_status="FAILED"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="FAILED", payment_status="FAILED"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0


def test_6_pending_orders_are_ignored(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-pend-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="PENDING_PAYMENT", payment_status="PENDING"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="PENDING_PAYMENT", payment_status="PENDING"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0


def test_7_cancelled_orders_are_ignored(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-canc-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="CANCELLED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="CANCELLED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="CANCELLED", payment_status="FAILED"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="CANCELLED", payment_status="FAILED"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0


def test_8_minimum_co_purchase_threshold_is_enforced(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    # Exactly 2 co-purchases
    for i in range(2):
        session_id = f"sess-thresh-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    # Threshold = 3 -> 0 opportunities
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0

    # Threshold = 2 -> 1 opportunity
    res2 = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=2")
    assert res2.status_code == 200
    assert res2.json()["total_opportunities"] == 1


def test_9_merchant_isolation_is_enforced(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    m2_id = bundle_opp_setup["m2_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-iso-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    # M2 must not see M1's bundle opportunities
    res_m2 = client.get(f"/api/v1/merchants/{m2_id}/analytics/bundle-opportunities?min_co_purchases=1")
    assert res_m2.status_code == 200
    assert res_m2.json()["total_opportunities"] == 0


def test_10_bundle_price_uses_deterministic_bundle_engine(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-det-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    # Total original: 1000 + 1500 = 2500
    # 15% discount floor: 2500 * 0.85 = 2125
    # Combined cost: 600 + 900 = 1500. Margin min (18%): 1500 / 0.82 = 1829.27
    # Max(2125, 1829.27) = 2125
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2125.00")
    assert Decimal(str(opp["savings"])) == Decimal("375.00")


def test_11_bundle_discount_respects_merchant_max_discount(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    # Set merchant max discount to 10%
    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.max_discount_percent = Decimal("10.00")
    db.commit()

    for i in range(3):
        session_id = f"sess-disc-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    # 2500 - 10% = 2250
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2250.00")
    assert Decimal(str(opp["discount_percent"])) == Decimal("10.00")


def test_12_bundle_margin_respects_merchant_minimum_margin(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    # High min margin: 40% (cost is 1500 -> 1500 / 0.6 = 2500 minimum price)
    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.min_margin_percent = Decimal("40.00")
    pol.max_discount_percent = Decimal("30.00")
    db.commit()

    for i in range(3):
        session_id = f"sess-marg-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    # Margin floor takes precedence over 30% discount
    assert Decimal(str(opp["suggested_bundle_price"])) == Decimal("2500.00")
    assert Decimal(str(opp["discount_percent"])) == Decimal("0.00")


def test_13_bundle_max_order_value_is_respected(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    # Max order value = 1000 (below combined price 2125)
    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.max_order_value = Decimal("1000.00")
    db.commit()

    for i in range(3):
        session_id = f"sess-mov-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    # Rejected by bundle engine because price exceeds max_order_value
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 0


def test_14_out_of_stock_product_marks_deferred(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=0, reserved_quantity=0),  # Out of stock
        Inventory(product_id=p2_id, quantity=50, reserved_quantity=0),
    ])

    for i in range(3):
        session_id = f"sess-oos-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    assert opp["status"] == "DEFERRED_OUT_OF_STOCK"


def test_15_low_inventory_marks_opportunity_deferred_low_inventory(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=3, reserved_quantity=0),  # Critical/low
        Inventory(product_id=p2_id, quantity=50, reserved_quantity=0),
    ])

    for i in range(3):
        session_id = f"sess-low-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    assert opp["status"] == "DEFERRED_LOW_INVENTORY"


def test_16_negotiation_demand_marks_strong_bundle_opportunity(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=50, reserved_quantity=0),
        Inventory(product_id=p2_id, quantity=50, reserved_quantity=0),
    ])

    # 6 negotiations on both products
    for i in range(6):
        session_id = f"sess-str-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    assert opp["status"] == "STRONG_BUNDLE_OPPORTUNITY"


def test_17_opportunity_score_is_deterministic(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=50, reserved_quantity=0),
        Inventory(product_id=p2_id, quantity=50, reserved_quantity=0),
    ])

    for i in range(5):
        session_id = f"sess-score-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res1 = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    res2 = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    score1 = res1.json()["opportunities"][0]["opportunity_score"]
    score2 = res2.json()["opportunities"][0]["opportunity_score"]
    assert score1 == score2


def test_18_opportunity_score_remains_between_0_and_100(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    db.add_all([
        Inventory(product_id=p1_id, quantity=100, reserved_quantity=0),
        Inventory(product_id=p2_id, quantity=100, reserved_quantity=0),
    ])

    for i in range(25):
        session_id = f"sess-highvol-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    score = Decimal(str(res.json()["opportunities"][0]["opportunity_score"]))
    assert Decimal("0.00") <= score <= Decimal("100.00")


def test_19_quantity_aware_orders_handled_correctly(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    for i in range(3):
        session_id = f"sess-qty-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        # Order with quantity 5 each
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=5, unit_price=Decimal("1000.00"), total_amount=Decimal("5000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=5, unit_price=Decimal("1500.00"), total_amount=Decimal("7500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    assert res.status_code == 200
    assert res.json()["total_opportunities"] == 1


def test_20_duplicate_orders_do_not_inflate_co_purchase_counts(bundle_opp_setup):
    db = SessionLocal()
    m1_id = bundle_opp_setup["m1_id"]
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]

    session_id = "single-session-multiple-orders"
    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
    db.add_all([n1, n2])
    db.flush()

    # 3 orders for p1 and 3 orders for p2 all in ONE session
    for _ in range(3):
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    # One unique session = 1 co-purchase occurrence
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=1")
    assert res.status_code == 200
    assert res.json()["opportunities"][0]["times_bought_together"] == 1


def test_21_no_negative_inventory_values_used(bundle_opp_setup):
    db = SessionLocal()
    p1_id = bundle_opp_setup["p1_id"]
    p2_id = bundle_opp_setup["p2_id"]
    m1_id = bundle_opp_setup["m1_id"]

    # Reserved > total -> available floored at 0
    db.add(Inventory(product_id=p1_id, quantity=2, reserved_quantity=10))
    db.add(Inventory(product_id=p2_id, quantity=10, reserved_quantity=0))

    for i in range(3):
        session_id = f"sess-neg-{i}"
        n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=session_id, status="ACCEPTED")
        n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id=session_id, status="ACCEPTED")
        db.add_all([n1, n2])
        db.flush()
        db.add(Order(merchant_id=m1_id, product_id=p1_id, negotiation_id=n1.id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID"))
        db.add(Order(merchant_id=m1_id, product_id=p2_id, negotiation_id=n2.id, quantity=1, unit_price=Decimal("1500.00"), total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))

    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities?min_co_purchases=3")
    opp = res.json()["opportunities"][0]
    # Because available stock is 0 for p1, status is DEFERRED_OUT_OF_STOCK
    assert opp["status"] == "DEFERRED_OUT_OF_STOCK"


def test_22_no_gemini_call_is_required_for_deterministic_opportunity_detection(bundle_opp_setup, monkeypatch):
    """Ensure the bundle opportunity endpoint succeeds without LLM services."""
    def fail_llm(*args, **kwargs):
        raise RuntimeError("LLM must not be called in deterministic opportunity detection")

    from app.services import llm_service
    monkeypatch.setattr(llm_service, "generate_content", fail_llm)

    m1_id = bundle_opp_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/bundle-opportunities")
    assert res.status_code == 200
