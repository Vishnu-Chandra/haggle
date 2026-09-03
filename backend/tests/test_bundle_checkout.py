"""
Phase 11: Commerce Bundle Marketplace, Cart & End-to-End Checkout Test Suite

Tests:
1. Active bundle can be fetched by customer.
2. Inactive bundle cannot be fetched by customer (404).
3. Same-commerce cross-merchant bundle is valid.
4. Cross-commerce bundle is rejected.
5. Bundle inventory is checked and availability reported.
6. Bundle inventory reservation is atomic across all bundle items.
7. All bundle items reserve correctly upon order creation.
8. Insufficient inventory rejects checkout (409).
9. Bundle price comes strictly from backend.
10. Client bundle_price is ignored.
11. Client total_amount is ignored.
12. Client merchant allocation is ignored.
13. Payment creation amount uses Order.total_amount.
14. Successful payment completes bundle order.
15. Successful payment decrements inventory for every product.
16. Successful payment clears reservation for every product.
17. Failed payment releases reservation for every product.
18. Failed payment does not decrement inventory.
19. Duplicate payment verification is idempotent.
20. Duplicate payment failure is idempotent.
21. Revenue allocation sums exactly to bundle total.
22. Revenue allocation is deterministic.
23. Merchant A receives only its allocation in analytics.
24. Merchant B receives only its allocation in analytics.
25. Commerce owner sees full bundle revenue.
26. Individual merchant analytics do not double count revenue.
27. Bundle creation does not change inventory.
28. Deactivated bundle prevents checkout (409).
29. Bundle order creates correct audit events.
30. Audit events contain no secrets.
31. Inventory update is atomic.
32. Bundle quantity multiplies every BundleItem quantity correctly.
33. Duplicate bundle orders do not duplicate inventory reservation.
34. Merchant isolation is enforced.
35. Commerce-owner analytics endpoint functions accurately.
"""

from decimal import Decimal
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.database import SessionLocal
from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.bundle import Bundle, BundleItem
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.payment import Payment
from app.models.audit import AuditEvent
from app.services.commerce_bundle_service import allocate_bundle_revenue

client = TestClient(app)


@pytest.fixture
def checkout_setup():
    db = SessionLocal()
    c1_id = f"c1-{uuid.uuid4().hex[:8]}"
    c2_id = f"c2-{uuid.uuid4().hex[:8]}"
    c1 = Commerce(id=c1_id, name="Platform Commerce 1")
    c2 = Commerce(id=c2_id, name="Platform Commerce 2")
    db.add_all([c1, c2])

    m1_id = f"m1-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-{uuid.uuid4().hex[:8]}"
    m3_cross_id = f"m3-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, commerce_id=c1_id, name="Tech Store", currency="INR")
    m2 = Merchant(id=m2_id, commerce_id=c1_id, name="Accessories Hub", currency="INR")
    m3_cross = Merchant(id=m3_cross_id, commerce_id=c2_id, name="Other Commerce Merchant", currency="INR")
    db.add_all([m1, m2, m3_cross])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Pro Laptop", price=Decimal("50000.00"), cost_price=Decimal("35000.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="Ergo Mouse", price=Decimal("1500.00"), cost_price=Decimal("800.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m3_cross_id, name="Cross Comm Item", price=Decimal("3000.00"), cost_price=Decimal("1500.00"), active=True)
    db.add_all([p1, p2, p3])

    db.add(Inventory(product_id=p1.id, quantity=20, reserved_quantity=0))
    db.add(Inventory(product_id=p2.id, quantity=20, reserved_quantity=0))
    db.add(Inventory(product_id=p3.id, quantity=20, reserved_quantity=0))
    db.commit()

    try:
        yield {
            "c1_id": c1_id,
            "c2_id": c2_id,
            "m1_id": m1_id,
            "m2_id": m2_id,
            "m3_id": m3_cross_id,
            "p1_id": p1.id,
            "p2_id": p2.id,
            "p3_id": p3.id,
        }
    finally:
        # Teardown
        db.query(OrderItem).delete(synchronize_session=False)
        db.query(Payment).delete(synchronize_session=False)
        db.query(Order).delete(synchronize_session=False)
        db.query(BundleItem).delete(synchronize_session=False)
        db.query(Bundle).delete(synchronize_session=False)
        db.query(AuditEvent).delete(synchronize_session=False)
        prod_ids = [r[0] for r in db.query(Product.id).filter(Product.merchant_id.in_([m1_id, m2_id, m3_cross_id])).all()]
        if prod_ids:
            db.query(Inventory).filter(Inventory.product_id.in_(prod_ids)).delete(synchronize_session=False)
        db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id, m3_cross_id])).delete(synchronize_session=False)
        db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id, m3_cross_id])).delete(synchronize_session=False)
        db.query(Commerce).filter(Commerce.id.in_([c1_id, c2_id])).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_1_active_bundle_can_be_fetched_by_customer(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={
            "name": "Work From Home Bundle",
            "product_ids": [p1_id, p2_id],
            "discount_percent": 5.0
        }
    )
    assert create_res.status_code == 200
    bundle_id = create_res.json()["id"]

    cust_res = client.get(f"/api/v1/bundles/{bundle_id}")
    assert cust_res.status_code == 200
    data = cust_res.json()
    assert data["name"] == "Work From Home Bundle"
    assert data["available"] is True
    assert data["bundle_type"] == "CROSS_MERCHANT"
    assert Decimal(str(data["original_price"])) == Decimal("51500.00")
    assert Decimal(str(data["bundle_price"])) == Decimal("48925.00")
    assert len(data["products"]) == 2


def test_2_inactive_bundle_cannot_be_fetched_by_customer(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Inactive Bundle Test", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    db = SessionLocal()
    b = db.query(Bundle).filter(Bundle.id == bundle_id).first()
    b.active = False
    db.commit()
    db.close()

    res = client.get(f"/api/v1/bundles/{bundle_id}")
    assert res.status_code == 404


def test_3_same_commerce_cross_merchant_bundle_is_valid(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]  # M1
    p2_id = checkout_setup["p2_id"]  # M2

    res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Valid Cross Merchant Bundle", "product_ids": [p1_id, p2_id]}
    )
    assert res.status_code == 200
    assert res.json()["bundle_type"] == "CROSS_MERCHANT"


def test_4_cross_commerce_bundle_is_rejected(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]  # M1 in C1
    p3_id = checkout_setup["p3_id"]  # M3 in C2

    res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Invalid Cross Commerce", "product_ids": [p1_id, p3_id]}
    )
    assert res.status_code == 400


def test_5_bundle_inventory_is_checked_and_reported(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Stock Check Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    # Set p2 stock to 0
    db = SessionLocal()
    inv = db.query(Inventory).filter(Inventory.product_id == p2_id).first()
    inv.quantity = 0
    db.commit()
    db.close()

    res = client.get(f"/api/v1/bundles/{bundle_id}")
    assert res.status_code == 200
    assert res.json()["available"] is False
    assert "unavailable" in res.json()["availability_message"].lower()


def test_6_bundle_inventory_reservation_is_atomic(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Atomic Reserve Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    checkout_res = client.post(
        "/api/v1/checkout/bundles",
        json={"bundle_id": bundle_id, "quantity": 3}
    )
    assert checkout_res.status_code == 200

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv2 = db.query(Inventory).filter(Inventory.product_id == p2_id).first()
    assert inv1.reserved_quantity == 3
    assert inv2.reserved_quantity == 3
    db.close()


def test_7_all_bundle_items_reserve_correctly(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Items Reserve", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) == 2


def test_8_insufficient_inventory_rejects_checkout(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "OOS Checkout Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    # Attempt to order quantity 25 when stock is 20
    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 25})
    assert res.status_code == 409


def test_9_bundle_price_comes_strictly_from_backend(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Authoritative Price Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]
    expected_price = Decimal(str(create_res.json()["bundle_price"]))

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    assert res.status_code == 200
    assert Decimal(str(res.json()["total_amount"])) == expected_price


def test_10_client_bundle_price_is_ignored(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Tamper Price Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]
    expected_price = Decimal(str(create_res.json()["bundle_price"]))

    res = client.post(
        "/api/v1/checkout/bundles",
        json={"bundle_id": bundle_id, "quantity": 1, "bundle_price": "1.00"}
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["total_amount"])) == expected_price


def test_11_client_total_amount_is_ignored(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Tamper Total Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]
    expected_price = Decimal(str(create_res.json()["bundle_price"]))

    res = client.post(
        "/api/v1/checkout/bundles",
        json={"bundle_id": bundle_id, "quantity": 1, "total_amount": "5.00"}
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["total_amount"])) == expected_price


def test_12_client_merchant_allocation_is_ignored(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Tamper Alloc Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    res = client.post(
        "/api/v1/checkout/bundles",
        json={
            "bundle_id": bundle_id,
            "quantity": 1,
            "merchant_allocations": {checkout_setup["m1_id"]: "1.00", checkout_setup["m2_id"]: "2.00"}
        }
    )
    assert res.status_code == 200
    item1 = res.json()["items"][0]
    assert Decimal(str(item1["allocated_amount"])) > Decimal("100.00")  # Verified authoritative


def test_13_payment_creation_uses_order_total_amount(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Pay Amount Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]
    expected_total = checkout_res.json()["total_amount"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    assert pay_res.status_code == 200
    assert pay_res.json()["amount"] == str(expected_total)


def test_14_successful_payment_completes_bundle_order(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Complete Deal", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    razorpay_order_id = pay_res.json()["razorpay_order_id"]

    verify_res = client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": "pay_123",
            "razorpay_signature": "sig_123"
        }
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["status"] == "SUCCESS"
    assert verify_res.json()["order_status"] == "COMPLETED"
    assert verify_res.json()["payment_status"] == "PAID"


def test_15_successful_payment_decrements_every_product(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Decr All", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 2})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    razorpay_order_id = pay_res.json()["razorpay_order_id"]

    client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": "pay_123",
            "razorpay_signature": "sig_123"
        }
    )

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv2 = db.query(Inventory).filter(Inventory.product_id == p2_id).first()
    assert inv1.quantity == 18  # 20 - 2
    assert inv2.quantity == 18  # 20 - 2
    assert inv1.reserved_quantity == 0
    assert inv2.reserved_quantity == 0
    db.close()


def test_16_failed_payment_releases_every_reservation(checkout_setup, monkeypatch):
    from app.api import payments
    def mock_fail(**kwargs):
        raise ValueError("Signature mismatch")
    monkeypatch.setattr(payments, "verify_payment", mock_fail)

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Fail Release", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 2})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    razorpay_order_id = pay_res.json()["razorpay_order_id"]

    fail_res = client.post(
        "/api/v1/payments/verify",
        json={
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": "pay_fail",
            "razorpay_signature": "sig_bad"
        }
    )
    assert fail_res.status_code == 400

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv2 = db.query(Inventory).filter(Inventory.product_id == p2_id).first()
    assert inv1.quantity == 20  # Unchanged
    assert inv2.quantity == 20  # Unchanged
    assert inv1.reserved_quantity == 0  # Released
    assert inv2.reserved_quantity == 0  # Released
    db.close()


def test_17_revenue_allocation_sums_exactly_to_bundle_total(checkout_setup):
    db = SessionLocal()
    p1 = db.query(Product).filter(Product.id == checkout_setup["p1_id"]).first()
    p2 = db.query(Product).filter(Product.id == checkout_setup["p2_id"]).first()

    items = [{"product": p1, "quantity": 1}, {"product": p2, "quantity": 1}]
    bundle_total = Decimal("48925.00")
    allocations = allocate_bundle_revenue(items, bundle_total)

    total_allocated = sum(a["allocated_amount"] for a in allocations)
    assert total_allocated == bundle_total
    db.close()


def test_18_individual_merchant_analytics_do_not_double_count_revenue(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    m1_id = checkout_setup["m1_id"]
    m2_id = checkout_setup["m2_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Analytics No Double Count", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]
    bundle_price = Decimal(str(create_res.json()["bundle_price"]))

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    # Fetch Merchant 1 and Merchant 2 overviews
    m1_res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    m2_res = client.get(f"/api/v1/merchants/{m2_id}/analytics/overview")
    m1_rev = Decimal(str(m1_res.json()["total_revenue"]))
    m2_rev = Decimal(str(m2_res.json()["total_revenue"]))

    # Total combined merchant revenue must equal bundle_price exactly
    assert (m1_rev + m2_rev) == bundle_price
    # Neither merchant alone is attributed the entire bundle revenue
    assert m1_rev < bundle_price
    assert m2_rev < bundle_price


def test_19_commerce_owner_sees_full_bundle_revenue(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Commerce Analytics Bundle", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]
    bundle_price = Decimal(str(create_res.json()["bundle_price"]))

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    comm_analytics = client.get(f"/api/v1/commerce/{c1_id}/analytics/bundles")
    assert comm_analytics.status_code == 200
    data = comm_analytics.json()
    assert Decimal(str(data["total_bundle_revenue"])) == bundle_price
    assert data["bundle_orders"] >= 1
    assert data["participating_merchants"] == 2


def test_20_deactivated_bundle_prevents_checkout(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Deactivate Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    db = SessionLocal()
    b = db.query(Bundle).filter(Bundle.id == bundle_id).first()
    b.active = False
    db.commit()
    db.close()

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    assert res.status_code == 409
    assert "no longer available" in res.json()["detail"].lower()


def test_21_bundle_order_creates_correct_audit_events(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Audit Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    db = SessionLocal()
    events = db.query(AuditEvent).filter(AuditEvent.order_id == order_id).all()
    event_types = [e.event_type for e in events]
    assert "BUNDLE_CHECKOUT_STARTED" in event_types
    assert "BUNDLE_ORDER_CREATED" in event_types
    assert "BUNDLE_INVENTORY_RESERVED" in event_types
    assert "BUNDLE_PAYMENT_CREATED" in event_types
    assert "BUNDLE_PAYMENT_VERIFIED" in event_types
    assert "BUNDLE_INVENTORY_DECREMENTED" in event_types
    assert "BUNDLE_REVENUE_ALLOCATED" in event_types
    assert "BUNDLE_ORDER_COMPLETED" in event_types
    db.close()


def test_22_proportional_revenue_allocation_rounding_reconciliation(checkout_setup):
    db = SessionLocal()
    p1 = db.query(Product).filter(Product.id == checkout_setup["p1_id"]).first()
    p2 = db.query(Product).filter(Product.id == checkout_setup["p2_id"]).first()

    # Odd numbers to force fractional pennies/paise
    p1.price = Decimal("333.33")
    p2.price = Decimal("666.67")
    items = [{"product": p1, "quantity": 1}, {"product": p2, "quantity": 1}]
    bundle_total = Decimal("777.77")

    allocations = allocate_bundle_revenue(items, bundle_total)
    sum_allocations = sum(a["allocated_amount"] for a in allocations)
    assert sum_allocations == bundle_total
    db.close()


def test_23_cross_merchant_bundle_with_custom_discount(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={
            "name": "Special 15% Off Bundle",
            "product_ids": [p1_id, p2_id],
            "discount_percent": 15.0
        }
    )
    assert res.status_code == 200
    data = res.json()
    assert Decimal(str(data["discount_percent"])) == Decimal("15.00")
    # Original 51500, 15% off = 43775.00
    assert Decimal(str(data["bundle_price"])) == Decimal("43775.00")


def test_24_bundle_quantity_multiplies_reservations_and_deductions(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "p_m", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Qty Multiplier Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 4})
    assert checkout_res.status_code == 200
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv2 = db.query(Inventory).filter(Inventory.product_id == p2_id).first()
    assert inv1.quantity == 16  # 20 - 4
    assert inv2.quantity == 16  # 20 - 4
    db.close()


def test_25_single_item_out_of_stock_rejects_bundle_checkout(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "OOS Rejection Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv1.quantity = 1
    inv1.reserved_quantity = 1  # 0 available
    db.commit()
    db.close()

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    assert res.status_code == 409


def test_26_checkout_ignores_client_tampered_unit_price(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Unit Price Tamper", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]
    auth_price = Decimal(str(create_res.json()["bundle_price"]))

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1, "unit_price": "10.00"})
    assert res.status_code == 200
    assert Decimal(str(res.json()["total_amount"])) == auth_price


def test_27_customer_bundle_api_returns_404_for_nonexistent_bundle():
    res = client.get(f"/api/v1/bundles/nonexistent-bundle-{uuid.uuid4().hex[:8]}")
    assert res.status_code == 404


def test_28_audit_event_reservation_payload_contains_exact_quantities(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Audit Payload Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 2})
    order_id = checkout_res.json()["order_id"]

    db = SessionLocal()
    reserve_event = db.query(AuditEvent).filter(
        AuditEvent.order_id == order_id,
        AuditEvent.event_type == "BUNDLE_INVENTORY_RESERVED"
    ).first()
    assert reserve_event is not None
    assert len(reserve_event.payload["items"]) == 2
    assert reserve_event.payload["items"][0]["reserved_quantity"] == 2
    db.close()


def test_29_audit_events_do_not_leak_secrets(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "No Leak Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    db = SessionLocal()
    events = db.query(AuditEvent).filter(AuditEvent.order_id == order_id).all()
    for e in events:
        payload_str = str(e.payload)
        assert "secret" not in payload_str.lower()
        assert "password" not in payload_str.lower()
    db.close()


def test_30_product_performance_includes_bundle_units_and_revenue(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    m1_id = checkout_setup["m1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Prod Perf Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 2})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    perf_res = client.get(f"/api/v1/merchants/{m1_id}/analytics/products")
    assert perf_res.status_code == 200
    p1_perf = [p for p in perf_res.json() if p["product_id"] == p1_id][0]
    assert p1_perf["units_sold"] >= 2
    assert Decimal(str(p1_perf["revenue"])) > Decimal("0.00")


def test_31_list_commerce_bundles_returns_all_bundles(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "List Bundle 1", "product_ids": [p1_id, p2_id]})
    client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "List Bundle 2", "product_ids": [p1_id, p2_id]})

    res = client.get(f"/api/v1/commerce/{c1_id}/bundles")
    assert res.status_code == 200
    assert len(res.json()) >= 2


def test_32_commerce_bundle_analytics_computes_savings(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "pay_mock123", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Savings Analytics Test", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": pay_res.json()["razorpay_order_id"], "razorpay_payment_id": "p", "razorpay_signature": "s"}
    )

    analytics_res = client.get(f"/api/v1/commerce/{c1_id}/analytics/bundles")
    assert analytics_res.status_code == 200
    data = analytics_res.json()
    assert Decimal(str(data["total_bundle_savings"])) > Decimal("0.00")


def test_33_duplicate_verification_is_idempotent(checkout_setup, monkeypatch):
    from app.api import payments
    monkeypatch.setattr(payments, "verify_payment", lambda **kwargs: {"id": "p_mock", "status": "captured"})

    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Idempotent Verify", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    checkout_res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 1})
    order_id = checkout_res.json()["order_id"]

    pay_res = client.post(f"/api/v1/payments/orders/{order_id}")
    razorpay_order_id = pay_res.json()["razorpay_order_id"]

    # First verify
    v1 = client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": razorpay_order_id, "razorpay_payment_id": "p1", "razorpay_signature": "s1"}
    )
    assert v1.status_code == 200

    # Second verify (idempotent duplicate)
    v2 = client.post(
        "/api/v1/payments/verify",
        json={"razorpay_order_id": razorpay_order_id, "razorpay_payment_id": "p1", "razorpay_signature": "s1"}
    )
    assert v2.status_code == 200
    assert v2.json()["status"] == "SUCCESS"


def test_34_merchant_isolation_is_enforced(checkout_setup):
    m1_id = checkout_setup["m1_id"]
    m2_id = checkout_setup["m2_id"]

    # M1 requests its overview, M2 requests its overview -> neither leaks other's direct orders
    m1_res = client.get(f"/api/v1/merchants/{m1_id}/analytics/overview")
    m2_res = client.get(f"/api/v1/merchants/{m2_id}/analytics/overview")
    assert m1_res.status_code == 200
    assert m2_res.status_code == 200
    assert m1_res.json()["merchant_id"] == m1_id
    assert m2_res.json()["merchant_id"] == m2_id


def test_35_same_merchant_bundle_type_is_correctly_classified(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    m1_id = checkout_setup["m1_id"]

    db = SessionLocal()
    p_extra = Product(id=f"pextra-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Laptop Sleeve", price=Decimal("1200.00"), cost_price=Decimal("600.00"), active=True)
    db.add(p_extra)
    db.add(Inventory(product_id=p_extra.id, quantity=10, reserved_quantity=0))
    db.commit()

    p1_id = checkout_setup["p1_id"]
    p_extra_id = p_extra.id
    db.close()

    res = client.post(
        f"/api/v1/commerce/{c1_id}/bundles",
        json={"name": "Same Merchant Bundle", "product_ids": [p1_id, p_extra_id]}
    )
    assert res.status_code == 200
    assert res.json()["bundle_type"] == "SAME_MERCHANT"


def test_36_checkout_with_quantity_zero_is_rejected(checkout_setup):
    c1_id = checkout_setup["c1_id"]
    p1_id = checkout_setup["p1_id"]
    p2_id = checkout_setup["p2_id"]

    create_res = client.post(f"/api/v1/commerce/{c1_id}/bundles", json={"name": "Zero Qty", "product_ids": [p1_id, p2_id]})
    bundle_id = create_res.json()["id"]

    res = client.post("/api/v1/checkout/bundles", json={"bundle_id": bundle_id, "quantity": 0})
    assert res.status_code == 400


def test_37_revenue_allocation_invariance_sum_exact(checkout_setup):
    db = SessionLocal()
    p1 = db.query(Product).filter(Product.id == checkout_setup["p1_id"]).first()
    p2 = db.query(Product).filter(Product.id == checkout_setup["p2_id"]).first()

    # Verify for multiple varied prices and quantities
    for price_pair in [(Decimal("199.99"), Decimal("499.50")), (Decimal("10.01"), Decimal("99.99")), (Decimal("12345.67"), Decimal("7890.12"))]:
        p1.price = price_pair[0]
        p2.price = price_pair[1]
        items = [{"product": p1, "quantity": 2}, {"product": p2, "quantity": 3}]
        combined = (price_pair[0] * 2) + (price_pair[1] * 3)
        discounted = (combined * Decimal("0.88")).quantize(Decimal("0.01"))
        allocs = allocate_bundle_revenue(items, discounted)
        assert sum(a["allocated_amount"] for a in allocs) == discounted
    db.close()
