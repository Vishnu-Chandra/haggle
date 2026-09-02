"""
Phase 9C: Inventory Intelligence Test Suite

Covers:
1. Empty inventory returns zero summary.
2. Available stock = quantity - reserved_quantity.
3. Reserved inventory is not counted as available.
4. Out-of-stock classification.
5. Critical stock classification.
6. Low stock classification.
7. Healthy stock classification.
8. Completed orders contribute to sales velocity.
9. Failed orders do not contribute to sales velocity.
10. Pending orders do not contribute to sales velocity.
11. Units per day calculation.
12. Units per week calculation.
13. Days of stock calculation.
14. Zero sales velocity returns null stock-cover values.
15. Restock priority HIGH.
16. Restock priority MEDIUM.
17. Restock priority LOW.
18. Overstock detection.
19. No-sales detection.
20. High negotiation demand + low inventory detection.
21. Merchant A cannot see Merchant B inventory (strict isolation).
22. Product-level inventory metrics are correct.
23. Quantity-aware orders affect sales velocity correctly.
24. Analysis period is correctly applied.
25. No negative available inventory is reported.
26. No NaN/Infinity values are returned.
"""

from decimal import Decimal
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

client = TestClient(app)


@pytest.fixture
def inv_setup():
    """Create fresh isolated merchants, products, inventory records, and tear down."""
    db = SessionLocal()
    m1_id = f"m1-inv-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-inv-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Inventory Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Inventory Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Prod 1", price=Decimal("1000.00"), cost_price=Decimal("600.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Prod 2", price=Decimal("500.00"), cost_price=Decimal("300.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="Prod M2", price=Decimal("2000.00"), cost_price=Decimal("1200.00"), active=True)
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
    db.query(Order).filter(Order.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Negotiation).filter(Negotiation.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.product_id.in_([p1.id, p2.id, p3.id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_empty_inventory_returns_zero_summary():
    db = SessionLocal()
    m_id = f"m-empty-{uuid.uuid4().hex[:8]}"
    db.add(Merchant(id=m_id, name="Empty Merchant", currency="INR"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m_id}/analytics/inventory")
    assert res.status_code == 200
    data = res.json()
    assert data["summary"]["total_products"] == 0
    assert data["summary"]["total_units"] == 0
    assert data["summary"]["available_units"] == 0
    assert len(data["products"]) == 0


def test_2_available_stock_equals_quantity_minus_reserved(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=50, reserved_quantity=10))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["total"] == 50
    assert p1_data["stock"]["reserved"] == 10
    assert p1_data["stock"]["available"] == 40


def test_3_reserved_inventory_is_not_counted_as_available(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 10 units total, all 10 reserved -> 0 available
    db.add(Inventory(product_id=p1_id, quantity=10, reserved_quantity=10))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["available"] == 0
    assert p1_data["stock"]["status"] == "OUT_OF_STOCK"


def test_4_out_of_stock_classification(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=0, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "OUT_OF_STOCK"


def test_5_critical_stock_classification(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=4, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "CRITICAL"


def test_6_low_stock_classification(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=9, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "LOW"


def test_7_healthy_stock_classification(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=25, reserved_quantity=0))
    # Add steady sales so it's not NO_SALES or OVERSTOCKED (e.g. 15 sold in 30 days = 0.5/day -> 50 days of stock cover)
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=15, unit_price=Decimal("1000.00"), total_amount=Decimal("15000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "HEALTHY"


def test_8_completed_orders_contribute_to_sales_velocity(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    # 30 units sold in 30 days = 1 unit/day
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["sales"]["units_sold"] == 30
    assert Decimal(str(p1_data["sales"]["units_per_day"])) == Decimal("1.00")
    assert Decimal(str(p1_data["sales"]["units_per_week"])) == Decimal("7.00")


def test_9_failed_orders_do_not_contribute_to_velocity(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="FAILED", payment_status="FAILED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["sales"]["units_sold"] == 0
    assert Decimal(str(p1_data["sales"]["units_per_day"])) == Decimal("0.00")


def test_10_pending_orders_do_not_contribute_to_velocity(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=20, unit_price=Decimal("1000.00"), total_amount=Decimal("20000.00"), status="PENDING_PAYMENT", payment_status="PENDING"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["sales"]["units_sold"] == 0


def test_11_units_per_day_calculation(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=60, reserved_quantity=0))
    # 60 units sold in 30 days = 2.00 units/day
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=60, unit_price=Decimal("1000.00"), total_amount=Decimal("60000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert Decimal(str(p1_data["sales"]["units_per_day"])) == Decimal("2.00")


def test_12_units_per_week_calculation(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=60, reserved_quantity=0))
    # 30 units in 30 days -> 1/day -> 7/week
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert Decimal(str(p1_data["sales"]["units_per_week"])) == Decimal("7.00")


def test_13_days_of_stock_calculation(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 20 units available, velocity = 2 units/day -> 10 days of stock
    db.add(Inventory(product_id=p1_id, quantity=20, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=60, unit_price=Decimal("1000.00"), total_amount=Decimal("60000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert Decimal(str(p1_data["stock_cover"]["days"])) == Decimal("10.00")


def test_14_zero_sales_velocity_returns_null_stock_cover(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=50, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock_cover"]["days"] is None
    assert p1_data["stock_cover"]["weeks"] is None


def test_15_restock_priority_high(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 5 units available, velocity = 1/day -> 5 days of stock (<= 7 days) -> HIGH
    db.add(Inventory(product_id=p1_id, quantity=5, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["restock_priority"] == "HIGH"


def test_16_restock_priority_medium(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 10 units available, velocity = 1/day -> 10 days of stock (8 to 14 days) -> MEDIUM
    db.add(Inventory(product_id=p1_id, quantity=10, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["restock_priority"] == "MEDIUM"


def test_17_restock_priority_low(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 30 units available, velocity = 1/day -> 30 days of stock (> 14 days) -> LOW
    db.add(Inventory(product_id=p1_id, quantity=30, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["restock_priority"] == "LOW"


def test_18_overstock_detection(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 100 units available, velocity = 1 unit/day -> 100 days of stock (> 60) -> OVERSTOCKED
    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=30, unit_price=Decimal("1000.00"), total_amount=Decimal("30000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "OVERSTOCKED"


def test_19_no_sales_detection(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=25, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["status"] == "NO_SALES"


def test_20_high_demand_low_inventory_detection(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # 4 units available (CRITICAL), 6 negotiations -> HIGH_DEMAND_LOW_STOCK
    db.add(Inventory(product_id=p1_id, quantity=4, reserved_quantity=0))
    for i in range(6):
        db.add(Negotiation(merchant_id=m1_id, product_id=p1_id, buyer_session_id=f"s{i}", status="ACCEPTED"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["demand_inventory_status"] == "HIGH_DEMAND_LOW_STOCK"


def test_21_merchant_isolation_enforced(inv_setup):
    db = SessionLocal()
    m1_id = inv_setup["m1_id"]
    m2_id = inv_setup["m2_id"]
    p3_id = inv_setup["p3_id"]

    db.add(Inventory(product_id=p3_id, quantity=999, reserved_quantity=0))
    db.commit()
    db.close()

    res_m1 = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res_m1.status_code == 200
    product_ids_m1 = [p["product_id"] for p in res_m1.json()["products"]]
    assert p3_id not in product_ids_m1
    assert res_m1.json()["summary"]["total_units"] == 0


def test_22_product_level_inventory_metrics_correct(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=40, reserved_quantity=5))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=10, unit_price=Decimal("1000.00"), total_amount=Decimal("10000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["product_id"] == p1_id
    assert p1_data["stock"]["available"] == 35
    assert p1_data["sales"]["orders"] == 1


def test_23_quantity_aware_orders_affect_velocity_correctly(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    # Single order of 60 units in 30 days
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=60, unit_price=Decimal("1000.00"), total_amount=Decimal("60000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=30")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["sales"]["units_sold"] == 60
    assert Decimal(str(p1_data["sales"]["units_per_day"])) == Decimal("2.00")


def test_24_analysis_period_correctly_applied(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=100, reserved_quantity=0))
    db.add(Order(merchant_id=m1_id, product_id=p1_id, quantity=10, unit_price=Decimal("1000.00"), total_amount=Decimal("10000.00"), status="COMPLETED", payment_status="PAID"))
    db.commit()
    db.close()

    # 10 units in 10 days = 1.00/day
    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory?days=10")
    assert res.status_code == 200
    assert res.json()["analysis_period_days"] == 10
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert Decimal(str(p1_data["sales"]["units_per_day"])) == Decimal("1.00")


def test_25_no_negative_available_inventory(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    # In case reserved > quantity, available should be floored at 0
    db.add(Inventory(product_id=p1_id, quantity=5, reserved_quantity=10))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    p1_data = next(p for p in res.json()["products"] if p["product_id"] == p1_id)
    assert p1_data["stock"]["available"] == 0


def test_26_no_nan_or_infinity_values_returned(inv_setup):
    db = SessionLocal()
    p1_id = inv_setup["p1_id"]
    m1_id = inv_setup["m1_id"]

    db.add(Inventory(product_id=p1_id, quantity=0, reserved_quantity=0))
    db.commit()
    db.close()

    res = client.get(f"/api/v1/merchants/{m1_id}/analytics/inventory")
    assert res.status_code == 200
    raw_text = res.text
    assert "nan" not in raw_text.lower()
    assert "inf" not in raw_text.lower()
    assert "null" in raw_text  # Stock cover is cleanly null when sales are 0
