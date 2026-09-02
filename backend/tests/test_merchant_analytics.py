"""
Phase 9A: Merchant Analytics Test Suite

Covers:
1. Empty merchant returns zero metrics.
2. Completed order contributes to revenue.
3. Failed order does not contribute to revenue.
4. Pending order does not contribute to revenue.
5. Profit is calculated using product cost.
6. Quantity correctly affects revenue.
7. Average order value is correct.
8. Top products are sorted by revenue.
9. Units sold are correct.
10. Order count is correct.
11. Negotiation count is correct.
12. Acceptance rate is correct.
13. Rejected negotiations are not counted as accepted.
14. Cancelled negotiations are not counted as accepted.
15. Accepted offers contribute to negotiated metrics.
16. Merchant A cannot see Merchant B's analytics (strict isolation).
17. No payment secrets appear in analytics responses.
18. Decimal values are returned consistently.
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

client = TestClient(app)


@pytest.fixture
def fresh_merchants():
    """Create isolated test merchants with clean state."""
    db = SessionLocal()
    m1_id = f"merchant-test-1-{uuid.uuid4().hex[:8]}"
    m2_id = f"merchant-test-2-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Analytics Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Analytics Merchant 2", currency="INR")
    db.add(m1)
    db.add(m2)

    # Add products for M1
    p1 = Product(
        id=f"prod-1-{uuid.uuid4().hex[:8]}",
        merchant_id=m1_id,
        name="Alpha Widget",
        price=Decimal("1000.00"),
        cost_price=Decimal("600.00"),
        active=True
    )
    p2 = Product(
        id=f"prod-2-{uuid.uuid4().hex[:8]}",
        merchant_id=m1_id,
        name="Beta Gadget",
        price=Decimal("500.00"),
        cost_price=Decimal("200.00"),
        active=True
    )
    db.add(p1)
    db.add(p2)

    # Add product for M2
    p3 = Product(
        id=f"prod-3-{uuid.uuid4().hex[:8]}",
        merchant_id=m2_id,
        name="Gamma Tool",
        price=Decimal("2000.00"),
        cost_price=Decimal("1200.00"),
        active=True
    )
    db.add(p3)
    db.commit()

    yield {
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id
    }

    # Cleanup
    db.query(Order).filter(Order.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Offer).filter(Offer.negotiation_id.in_(
        db.query(Negotiation.id).filter(Negotiation.merchant_id.in_([m1_id, m2_id]))
    )).delete(synchronize_session=False)
    db.query(Negotiation).filter(Negotiation.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_empty_merchant_returns_zero_metrics(fresh_merchants):
    m1_id = fresh_merchants["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["total_revenue"])) == Decimal("0.00")
    assert data["total_orders"] == 0
    assert data["completed_orders"] == 0
    assert Decimal(str(data["total_profit"])) == Decimal("0.00")
    assert Decimal(str(data["average_order_value"])) == Decimal("0.00")
    assert data["total_negotiations"] == 0
    assert Decimal(str(data["negotiation_acceptance_rate"])) == Decimal("0.00")


def test_2_completed_order_contributes_to_revenue(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    order = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(order)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["total_revenue"])) == Decimal("1000.00")
    assert data["completed_orders"] == 1


def test_3_failed_order_does_not_contribute_to_revenue(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    order = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="FAILED",
        payment_status="FAILED"
    )
    db.add(order)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["total_revenue"])) == Decimal("0.00")
    assert data["failed_orders"] == 1
    assert data["completed_orders"] == 0


def test_4_pending_order_does_not_contribute_to_revenue(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    order = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="PENDING_PAYMENT",
        payment_status="PENDING"
    )
    db.add(order)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["total_revenue"])) == Decimal("0.00")
    assert data["pending_orders"] == 1
    assert data["completed_orders"] == 0


def test_5_profit_is_calculated_using_product_cost(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]  # price = 1000, cost = 600

    order = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=2,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("2000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(order)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    # Revenue = 2000, Cost = 600 * 2 = 1200 => Profit = 800
    assert Decimal(str(data["total_profit"])) == Decimal("800.00")


def test_6_quantity_correctly_affects_revenue(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p2_id = fresh_merchants["p2_id"]  # price = 500

    order = Order(
        merchant_id=m1_id,
        product_id=p2_id,
        quantity=5,
        unit_price=Decimal("500.00"),
        total_amount=Decimal("2500.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(order)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/products")
    assert res.status_code == 200
    products = res.json()
    beta = next(p for p in products if p["product_id"] == p2_id)
    assert beta["units_sold"] == 5
    assert Decimal(str(beta["revenue"])) == Decimal("2500.00")


def test_7_average_order_value_is_correct(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    # Order 1: 1000.00
    o1 = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    # Order 2: 2000.00
    o2 = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=2,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("2000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add_all([o1, o2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    # Total revenue = 3000, 2 orders => AOV = 1500.00
    assert Decimal(str(data["average_order_value"])) == Decimal("1500.00")


def test_8_top_products_are_sorted_by_revenue(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]
    p2_id = fresh_merchants["p2_id"]

    # P2 sold for 3000
    o1 = Order(
        merchant_id=m1_id,
        product_id=p2_id,
        quantity=6,
        unit_price=Decimal("500.00"),
        total_amount=Decimal("3000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    # P1 sold for 1000
    o2 = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add_all([o1, o2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/products")
    assert res.status_code == 200
    products = res.json()
    assert products[0]["product_id"] == p2_id
    assert Decimal(str(products[0]["revenue"])) == Decimal("3000.00")
    assert products[1]["product_id"] == p1_id
    assert Decimal(str(products[1]["revenue"])) == Decimal("1000.00")


def test_9_units_sold_are_correct(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    o1 = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=3,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("3000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    o2 = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=4,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("4000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add_all([o1, o2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/products")
    assert res.status_code == 200
    products = res.json()
    alpha = next(p for p in products if p["product_id"] == p1_id)
    assert alpha["units_sold"] == 7


def test_10_order_count_is_correct(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    o1 = Order(merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="COMPLETED", payment_status="PAID")
    o2 = Order(merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="PENDING_PAYMENT", payment_status="PENDING")
    o3 = Order(merchant_id=m1_id, product_id=p1_id, quantity=1, unit_price=Decimal("1000.00"), total_amount=Decimal("1000.00"), status="FAILED", payment_status="FAILED")
    db.add_all([o1, o2, o3])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["total_orders"] == 3
    assert data["completed_orders"] == 1
    assert data["pending_orders"] == 1
    assert data["failed_orders"] == 1


def test_11_negotiation_count_is_correct(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="COUNTERED")
    n3 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s3", status="REJECTED")
    db.add_all([n1, n2, n3])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["total_negotiations"] == 3
    assert data["accepted_negotiations"] == 1
    assert data["countered_negotiations"] == 1
    assert data["rejected_negotiations"] == 1


def test_12_acceptance_rate_is_correct(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    n2 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s2", status="REJECTED")
    db.add_all([n1, n2])
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    # 1 accepted out of 2 = 50.00%
    assert Decimal(str(data["negotiation_acceptance_rate"])) == Decimal("50.00")


def test_13_rejected_negotiations_not_counted_as_accepted(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="REJECTED")
    db.add(n1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["accepted_negotiations"] == 0
    assert data["rejected_negotiations"] == 1
    assert Decimal(str(data["negotiation_acceptance_rate"])) == Decimal("0.00")


def test_14_cancelled_negotiations_not_counted_as_accepted(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="CANCELLED")
    db.add(n1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["accepted_negotiations"] == 0
    assert data["cancelled_negotiations"] == 1


def test_15_accepted_offers_contribute_to_negotiated_metrics(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    n1 = Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id="s1", status="ACCEPTED")
    db.add(n1)
    db.flush()

    # Offer accepted at ₹850 with 15% discount
    off = Offer(
        negotiation_id=n1.id,
        original_price=Decimal("1000.00"),
        buyer_price=Decimal("850.00"),
        offered_price=Decimal("850.00"),
        discount_percent=Decimal("15.00"),
        status="ACCEPTED"
    )
    db.add(off)

    # Order completed for this negotiation
    o1 = Order(
        negotiation_id=n1.id,
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("850.00"),
        total_amount=Decimal("850.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o1)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["average_discount_percent"])) == Decimal("15.00")
    assert Decimal(str(data["average_negotiated_price"])) == Decimal("850.00")
    assert Decimal(str(data["negotiated_revenue"])) == Decimal("850.00")


def test_16_merchant_isolation_enforced(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    m2_id = fresh_merchants["m2_id"]
    p3_id = fresh_merchants["p3_id"]  # M2's product

    # Create M2 order for ₹2000
    o_m2 = Order(
        merchant_id=m2_id,
        product_id=p3_id,
        quantity=1,
        unit_price=Decimal("2000.00"),
        total_amount=Decimal("2000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o_m2)
    db.commit()
    db.close()

    # Query M1 analytics -> Must NOT contain M2's ₹2000
    res_m1 = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res_m1.status_code == 200
    data_m1 = res_m1.json()
    assert Decimal(str(data_m1["total_revenue"])) == Decimal("0.00")
    assert data_m1["completed_orders"] == 0

    # Query M2 analytics -> Must contain M2's ₹2000
    res_m2 = client.get(f"/api/v1/merchants/{m2_id}/analytics/overview")
    assert res_m2.status_code == 200
    data_m2 = res_m2.json()
    assert Decimal(str(data_m2["total_revenue"])) == Decimal("2000.00")
    assert data_m2["completed_orders"] == 1


def test_17_no_payment_secrets_in_analytics_responses(fresh_merchants):
    db = SessionLocal()
    m1_id = fresh_merchants["m1_id"]
    p1_id = fresh_merchants["p1_id"]

    o = Order(
        merchant_id=m1_id,
        product_id=p1_id,
        quantity=1,
        unit_price=Decimal("1000.00"),
        total_amount=Decimal("1000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db.add(o)
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/orders")
    assert res.status_code == 200
    orders_json = res.text.lower()
    assert "razorpay_secret" not in orders_json
    assert "secret" not in orders_json
    assert "signature" not in orders_json
    assert "api_key" not in orders_json


def test_18_decimal_values_returned_consistently(fresh_merchants):
    m1_id = fresh_merchants["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    assert res.status_code == 200
    data = res.json()
    # Check that decimal fields can be accurately cast to Decimal
    assert isinstance(Decimal(str(data["total_revenue"])), Decimal)
    assert isinstance(Decimal(str(data["total_profit"])), Decimal)
    assert isinstance(Decimal(str(data["average_order_value"])), Decimal)
    assert isinstance(Decimal(str(data["negotiation_acceptance_rate"])), Decimal)
    assert isinstance(Decimal(str(data["average_discount_percent"])), Decimal)
    assert isinstance(Decimal(str(data["average_negotiated_price"])), Decimal)
    assert isinstance(Decimal(str(data["negotiated_revenue"])), Decimal)
