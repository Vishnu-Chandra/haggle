"""
Phase 9B: Negotiation Analytics Test Suite

Covers:
1. Empty merchant returns zero metrics.
2. Total negotiations calculated correctly.
3. Accepted negotiations calculated correctly.
4. Rejected negotiations calculated correctly.
5. Cancelled negotiations calculated correctly.
6. Countered negotiations calculated correctly.
7. Acceptance rate calculated correctly.
8. Negotiation-to-order rate calculated correctly.
9. Accepted-to-order rate calculated correctly.
10. Negotiated revenue calculated correctly.
11. Negotiated profit calculated correctly.
12. Normal revenue calculated correctly.
13. Normal profit calculated correctly.
14. Average discount calculated correctly.
15. Maximum discount calculated correctly.
16. Total discount amount calculated correctly.
17. Product-level negotiation metrics calculated correctly.
18. Product acceptance rate calculated correctly.
19. Merchant A cannot see Merchant B analytics (strict isolation).
20. Failed/pending orders do not count as negotiated revenue.
21. Cancelled/rejected negotiations do not count as accepted.
22. Duplicate audit events do not incorrectly inflate completed sales.
23. Quantity-aware negotiated orders calculate revenue correctly.
24. Backend values are Decimal-safe and correctly serialized.
"""

from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import SessionLocal
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.order import Order
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent

client = TestClient(app)


@pytest.fixture
def test_setup():
    """Create fresh isolated merchants, products, and clean up afterwards."""
    db = SessionLocal()
    m1_id = f"m1-neg-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-neg-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Haggle Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Haggle Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(
        id=f"p1-neg-{uuid.uuid4().hex[:8]}",
        merchant_id=m1_id,
        name="Smart Keyboard",
        price=Decimal("2000.00"),
        cost_price=Decimal("1200.00"),
        active=True
    )
    p2 = Product(
        id=f"p2-neg-{uuid.uuid4().hex[:8]}",
        merchant_id=m1_id,
        name="Ergonomic Mouse",
        price=Decimal("1500.00"),
        cost_price=Decimal("900.00"),
        active=True
    )
    p3 = Product(
        id=f"p3-neg-{uuid.uuid4().hex[:8]}",
        merchant_id=m2_id,
        name="Competitor Headset",
        price=Decimal("3000.00"),
        cost_price=Decimal("1800.00"),
        active=True
    )
    db.add_all([p1, p2, p3])
    db.commit()

    yield {
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id,
    }

    # Teardown
    db.query(AuditEvent).filter(
        AuditEvent.negotiation_id.in_(
            db.query(Negotiation.id).filter(Negotiation.merchant_id.in_([m1_id, m2_id]))
        )
    ).delete(synchronize_session=False)
    db.query(Order).filter(Order.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Offer).filter(
        Offer.negotiation_id.in_(
            db.query(Negotiation.id).filter(Negotiation.merchant_id.in_([m1_id, m2_id]))
        )
    ).delete(synchronize_session=False)
    db.query(Negotiation).filter(Negotiation.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_empty_merchant_returns_zero_metrics(test_setup):
    m1_id = test_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    data = res.json()
    assert data["merchant_id"] == m1_id
    assert data["funnel"]["total"] == 0
    assert data["funnel"]["accepted"] == 0
    assert Decimal(str(data["funnel"]["acceptance_rate"])) == Decimal("0.00")
    assert Decimal(str(data["revenue"]["negotiated_revenue"])) == Decimal("0.00")
    assert Decimal(str(data["discounts"]["total_discount_amount"])) == Decimal("0.00")
    assert Decimal(str(data["comparison"]["normal_revenue"])) == Decimal("0.00")


def test_2_total_negotiations_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    for i in range(4):
        db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=f"s{i}", status="ACTIVE"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert res.json()["funnel"]["total"] == 4


def test_3_accepted_negotiations_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED"))
    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="ACCEPTED"))
    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s3", status="REJECTED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert res.json()["funnel"]["accepted"] == 2


def test_4_rejected_negotiations_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="REJECTED"))
    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="REJECTED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert res.json()["funnel"]["rejected"] == 2


def test_5_cancelled_negotiations_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="CANCELLED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert res.json()["funnel"]["cancelled"] == 1


def test_6_countered_negotiations_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="COUNTERED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert res.json()["funnel"]["countered"] == 1


def test_7_acceptance_rate_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    # 3 accepted out of 4 negotiations = 75.00%
    for _ in range(3):
        db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s", status="ACCEPTED"))
    db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s", status="REJECTED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["funnel"]["acceptance_rate"])) == Decimal("75.00")


def test_8_negotiation_to_order_rate_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    # 2 negotiations, 1 completed order = 50.00%
    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="REJECTED")
    db.add_all([n1, n2])
    db.flush()

    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1800.00"),
        total_amount=Decimal("1800.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["funnel"]["negotiation_to_order_rate"])) == Decimal("50.00")


def test_9_accepted_to_order_rate_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    # 2 accepted negotiations, 1 completed order = 50.00%
    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="ACCEPTED")
    db.add_all([n1, n2])
    db.flush()

    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1800.00"),
        total_amount=Decimal("1800.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["funnel"]["accepted_to_order_rate"])) == Decimal("50.00")


def test_10_negotiated_revenue_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=2,
        unit_price=Decimal("1700.00"),
        total_amount=Decimal("3400.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["revenue"]["negotiated_revenue"])) == Decimal("3400.00")


def test_11_negotiated_profit_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]  # cost = 1200

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    # Sold 2 units at 1700 each = 3400 total. Cost = 1200 * 2 = 2400 -> Profit = 1000
    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=2,
        unit_price=Decimal("1700.00"),
        total_amount=Decimal("3400.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["revenue"]["negotiated_profit"])) == Decimal("1000.00")


def test_12_normal_revenue_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    o_norm = Order(
        negotiation_id=None,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=3,
        unit_price=Decimal("2000.00"),
        total_amount=Decimal("6000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o_norm)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["comparison"]["normal_revenue"])) == Decimal("6000.00")
    assert res.json()["comparison"]["normal_orders"] == 1


def test_13_normal_profit_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]  # cost = 1200

    # 3 units for 6000 revenue. Cost = 1200 * 3 = 3600 -> Profit = 2400
    o_norm = Order(
        negotiation_id=None,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=3,
        unit_price=Decimal("2000.00"),
        total_amount=Decimal("6000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o_norm)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["comparison"]["normal_profit"])) == Decimal("2400.00")


def test_14_average_discount_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="ACCEPTED")
    db.add_all([n1, n2])
    db.flush()

    off1 = Offer(negotiation_id=n1.id, original_price=Decimal("2000.00"), buyer_price=Decimal("1800.00"), offered_price=Decimal("1800.00"), discount_percent=Decimal("10.00"), status="ACCEPTED")
    off2 = Offer(negotiation_id=n2.id, original_price=Decimal("2000.00"), buyer_price=Decimal("1600.00"), offered_price=Decimal("1600.00"), discount_percent=Decimal("20.00"), status="ACCEPTED")
    db.add_all([off1, off2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    # Average of 10% and 20% = 15.00%
    assert Decimal(str(res.json()["discounts"]["average_discount_percent"])) == Decimal("15.00")


def test_15_maximum_discount_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="ACCEPTED")
    db.add_all([n1, n2])
    db.flush()

    off1 = Offer(negotiation_id=n1.id, original_price=Decimal("2000.00"), buyer_price=Decimal("1800.00"), offered_price=Decimal("1800.00"), discount_percent=Decimal("10.00"), status="ACCEPTED")
    off2 = Offer(negotiation_id=n2.id, original_price=Decimal("2000.00"), buyer_price=Decimal("1500.00"), offered_price=Decimal("1500.00"), discount_percent=Decimal("25.00"), status="ACCEPTED")
    db.add_all([off1, off2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["discounts"]["maximum_discount_percent"])) == Decimal("25.00")
    assert Decimal(str(res.json()["discounts"]["minimum_discount_percent"])) == Decimal("10.00")


def test_16_total_discount_amount_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    # Original 2000, accepted 1750 => discount = 250
    off1 = Offer(negotiation_id=n1.id, original_price=Decimal("2000.00"), buyer_price=Decimal("1750.00"), offered_price=Decimal("1750.00"), discount_percent=Decimal("12.50"), status="ACCEPTED")
    db.add(off1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["discounts"]["total_discount_amount"])) == Decimal("250.00")


def test_17_product_level_negotiation_metrics_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=2,
        unit_price=Decimal("1750.00"),
        total_amount=Decimal("3500.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    products = res.json()["products"]
    kb = next(p for p in products if p["product_id"] == p1_id)
    assert kb["negotiations"] == 1
    assert kb["accepted_negotiations"] == 1
    assert Decimal(str(kb["negotiated_revenue"])) == Decimal("3500.00")


def test_18_product_acceptance_rate_calculated_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p2_id = test_setup["p2_id"]

    # 1 accepted out of 2 for P2 = 50%
    n1 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p2_id, buyer_session_id="s2", status="REJECTED")
    db.add_all([n1, n2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    products = res.json()["products"]
    mouse = next(p for p in products if p["product_id"] == p2_id)
    assert Decimal(str(mouse["acceptance_rate"])) == Decimal("50.00")


def test_19_merchant_isolation_enforced(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    m2_id = test_setup["m2_id"]
    p3_id = test_setup["p3_id"]

    n_m2 = Negotiation(merchant_id=m2_id, product_id=p3_id, buyer_session_id="s_m2", status="ACCEPTED")
    db.add(n_m2)
    db.flush()

    o_m2 = Order(
        negotiation_id=n_m2.id,
        merchant_id=m2_id,
        product_id=p3_id,
        quantity=1,
        unit_price=Decimal("2500.00"),
        total_amount=Decimal("2500.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o_m2)
    db.commit()
    db.close()

    # Query M1 -> Must not have M2's negotiation or revenue
    res_m1 = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res_m1.status_code == 200
    data_m1 = res_m1.json()
    assert data_m1["funnel"]["total"] == 0
    assert Decimal(str(data_m1["revenue"]["negotiated_revenue"])) == Decimal("0.00")


def test_20_failed_and_pending_orders_do_not_count_as_negotiated_revenue(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="ACCEPTED")
    db.add_all([n1, n2])
    db.flush()

    o_fail = Order(negotiation_id=n1.id, merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1700.00"), total_amount=Decimal("1700.00"), status="FAILED", payment_status="FAILED")
    o_pend = Order(negotiation_id=n2.id, merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1700.00"), total_amount=Decimal("1700.00"), status="PENDING_PAYMENT", payment_status="PENDING")
    db.add_all([o_fail, o_pend])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    assert Decimal(str(res.json()["revenue"]["negotiated_revenue"])) == Decimal("0.00")
    assert res.json()["funnel"]["completed_orders"] == 0


def test_21_cancelled_and_rejected_negotiations_not_counted_as_accepted(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n_can = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="CANCELLED")
    n_rej = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="REJECTED")
    db.add_all([n_can, n_rej])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    funnel = res.json()["funnel"]
    assert funnel["accepted"] == 0
    assert funnel["cancelled"] == 1
    assert funnel["rejected"] == 1


def test_22_duplicate_audit_events_do_not_inflate_sales(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    o1 = Order(negotiation_id=n1.id, merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1800.00"), total_amount=Decimal("1800.00"), status="COMPLETED", payment_status="PAID")
    db.add(o1)
    db.flush()

    # Add 5 audit events for this single order
    for _ in range(5):
        db.add(AuditEvent(negotiation_id=n1.id, order_id=o1.id, event_type="ORDER_CREATED", actor="SYSTEM", payload={}))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    # Sales counted from Order rows, not audit event count
    assert res.json()["funnel"]["completed_orders"] == 1
    assert Decimal(str(res.json()["revenue"]["negotiated_revenue"])) == Decimal("1800.00")


def test_23_quantity_aware_orders_calculate_revenue_correctly(test_setup):
    db = SessionLocal()
    m1_id = test_setup["m1_id"]
    p1_id = test_setup["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    # 4 units for ₹6800 total
    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=4,
        unit_price=Decimal("1700.00"),
        total_amount=Decimal("6800.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["revenue"]["negotiated_revenue"])) == Decimal("6800.00")
    assert data["revenue"]["negotiated_units_sold"] == 4


def test_24_backend_values_are_decimal_safe(test_setup):
    m1_id = test_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/negotiations")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(Decimal(str(data["funnel"]["acceptance_rate"])), Decimal)
    assert isinstance(Decimal(str(data["revenue"]["negotiated_revenue"])), Decimal)
    assert isinstance(Decimal(str(data["revenue"]["haggle_revenue_share"])), Decimal)
    assert isinstance(Decimal(str(data["discounts"]["average_discount_percent"])), Decimal)
    assert isinstance(Decimal(str(data["comparison"]["normal_revenue"])), Decimal)
