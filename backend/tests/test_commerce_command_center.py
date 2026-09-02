"""
Phase: Commerce Command Center & Multi-Merchant Aggregation Tests
=================================================================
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
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.bundle import Bundle, BundleItem
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.services.commerce_command_center import (
    get_commerce_command_center_overview,
    get_commerce_inventory_analytics,
    get_commerce_negotiation_analytics,
    get_commerce_merchant_performance,
    get_commerce_merchants
)
from app.services.merchant_analytics import get_merchant_overview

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
def commerce_fixture(db_session):
    # Commerce A
    comm_a = Commerce(id=str(uuid.uuid4()), name="Alpha Commerce")
    # Commerce B
    comm_b = Commerce(id=str(uuid.uuid4()), name="Beta Commerce")
    db_session.add_all([comm_a, comm_b])
    db_session.commit()

    # Merchants in Commerce A
    m_a1 = Merchant(id=str(uuid.uuid4()), commerce_id=comm_a.id, name="Tech Store", currency="INR")
    m_a2 = Merchant(id=str(uuid.uuid4()), commerce_id=comm_a.id, name="Audio Plus", currency="INR")
    # Merchant in Commerce B
    m_b1 = Merchant(id=str(uuid.uuid4()), commerce_id=comm_b.id, name="Style Wear", currency="INR")
    db_session.add_all([m_a1, m_a2, m_b1])
    db_session.commit()

    # Policies
    pol_a1 = MerchantPolicy(id=str(uuid.uuid4()), merchant_id=m_a1.id, negotiation_enabled=True, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("10.00"))
    pol_a2 = MerchantPolicy(id=str(uuid.uuid4()), merchant_id=m_a2.id, negotiation_enabled=True, max_discount_percent=Decimal("10.00"), min_margin_percent=Decimal("10.00"))
    pol_b1 = MerchantPolicy(id=str(uuid.uuid4()), merchant_id=m_b1.id, negotiation_enabled=False, max_discount_percent=Decimal("0.00"), min_margin_percent=Decimal("10.00"))
    db_session.add_all([pol_a1, pol_a2, pol_b1])
    db_session.commit()

    # Products
    # A1: Laptop (50000, cost 40000), Mouse (1500, cost 1000)
    p_laptop = Product(id=str(uuid.uuid4()), merchant_id=m_a1.id, name="Laptop", price=Decimal("50000.00"), cost_price=Decimal("40000.00"), active=True)
    p_mouse = Product(id=str(uuid.uuid4()), merchant_id=m_a1.id, name="Mouse", price=Decimal("1500.00"), cost_price=Decimal("1000.00"), active=True)
    # A2: Headset (3000, cost 2000)
    p_headset = Product(id=str(uuid.uuid4()), merchant_id=m_a2.id, name="Headset", price=Decimal("3000.00"), cost_price=Decimal("2000.00"), active=True)
    # B1: Shirt (800, cost 500)
    p_shirt = Product(id=str(uuid.uuid4()), merchant_id=m_b1.id, name="Shirt", price=Decimal("800.00"), cost_price=Decimal("500.00"), active=True)
    db_session.add_all([p_laptop, p_mouse, p_headset, p_shirt])
    db_session.commit()

    # Inventory
    db_session.add_all([
        Inventory(id=str(uuid.uuid4()), product_id=p_laptop.id, quantity=10, reserved_quantity=1),
        Inventory(id=str(uuid.uuid4()), product_id=p_mouse.id, quantity=55, reserved_quantity=0),  # Overstocked (>=50)
        Inventory(id=str(uuid.uuid4()), product_id=p_headset.id, quantity=4, reserved_quantity=0),  # Low stock (<=5)
        Inventory(id=str(uuid.uuid4()), product_id=p_shirt.id, quantity=20, reserved_quantity=0),
    ])
    db_session.commit()

    # Bundle in Commerce A: Mouse (A1) + Headset (A2) (Cross-merchant in same commerce)
    b_cross = Bundle(
        id=str(uuid.uuid4()),
        commerce_id=comm_a.id,
        merchant_id=m_a1.id,
        bundle_type="CROSS_MERCHANT",
        name="Audio Workstation Bundle",
        original_price=Decimal("4500.00"),
        bundle_price=Decimal("4000.00"),
        discount_percent=Decimal("11.11"),
        active=True
    )
    db_session.add(b_cross)
    db_session.flush()

    db_session.add(BundleItem(id=str(uuid.uuid4()), bundle_id=b_cross.id, product_id=p_mouse.id, quantity=1))
    db_session.add(BundleItem(id=str(uuid.uuid4()), bundle_id=b_cross.id, product_id=p_headset.id, quantity=1))
    db_session.commit()

    return {
        "comm_a": comm_a,
        "comm_b": comm_b,
        "m_a1": m_a1,
        "m_a2": m_a2,
        "m_b1": m_b1,
        "p_laptop": p_laptop,
        "p_mouse": p_mouse,
        "p_headset": p_headset,
        "p_shirt": p_shirt,
        "b_cross": b_cross,
    }


def test_1_commerce_with_no_merchants(db_session):
    """1. Empty commerce returns zero metrics safely without error."""
    empty_comm = Commerce(id=str(uuid.uuid4()), name="Empty Commerce")
    db_session.add(empty_comm)
    db_session.commit()

    overview = get_commerce_command_center_overview(db_session, empty_comm.id)
    assert overview["merchant_count"] == 0
    assert overview["product_count"] == 0
    assert overview["revenue"]["total_revenue"] == Decimal("0.00")
    assert overview["revenue"]["total_profit"] == Decimal("0.00")
    assert overview["revenue"]["average_order_value"] == Decimal("0.00")
    assert overview["inventory"]["products_monitored"] == 0
    assert overview["negotiation"]["total_sessions"] == 0


def test_2_commerce_with_one_merchant(db_session):
    """2. Commerce with one merchant accurately mirrors single merchant totals."""
    comm = Commerce(id=str(uuid.uuid4()), name="Solo Commerce")
    db_session.add(comm)
    db_session.commit()

    m = Merchant(id=str(uuid.uuid4()), commerce_id=comm.id, name="Solo Store")
    db_session.add(m)
    db_session.commit()

    p = Product(id=str(uuid.uuid4()), merchant_id=m.id, name="Gadget", price=Decimal("1000.00"), cost_price=Decimal("700.00"), active=True)
    db_session.add(p)
    db_session.flush()
    db_session.add(Inventory(id=str(uuid.uuid4()), product_id=p.id, quantity=15, reserved_quantity=0))
    db_session.commit()

    # Completed order
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=m.id, product_id=p.id, quantity=2, unit_price=Decimal("1000.00"), total_amount=Decimal("2000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    overview = get_commerce_command_center_overview(db_session, comm.id)
    assert overview["merchant_count"] == 1
    assert overview["product_count"] == 1
    assert overview["revenue"]["total_revenue"] == Decimal("2000.00")
    assert overview["revenue"]["total_profit"] == Decimal("600.00")
    assert overview["revenue"]["average_order_value"] == Decimal("2000.00")


def test_3_commerce_with_multiple_merchants(db_session, commerce_fixture):
    """3. Aggregates metrics across multiple merchants belonging to the commerce."""
    f = commerce_fixture
    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview["merchant_count"] == 2
    assert overview["product_count"] == 3


def test_4_commerce_isolation(db_session, commerce_fixture, client):
    """4. Commerce A command center never includes metrics or merchants from Commerce B."""
    f = commerce_fixture
    # Add order in Commerce B
    db_session.add(Order(
        id=str(uuid.uuid4()),
        merchant_id=f["m_b1"].id,
        product_id=f["p_shirt"].id,
        quantity=1,
        total_amount=Decimal("800.00"),
        status="COMPLETED",
        payment_status="PAID"
    ))
    db_session.commit()

    overview_a = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview_a["revenue"]["total_revenue"] == Decimal("0.00")  # B's order is not included in A!

    perf_a = get_commerce_merchant_performance(db_session, f["comm_a"].id)
    merchant_ids_in_a = [p["merchant_id"] for p in perf_a]
    assert f["m_b1"].id not in merchant_ids_in_a


def test_5_revenue_aggregation(db_session, commerce_fixture):
    """5. Direct completed orders across merchants sum correctly."""
    f = commerce_fixture
    # Direct order for M_A1 (Laptop: 50000)
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_laptop"].id, quantity=1, total_amount=Decimal("50000.00"), status="COMPLETED", payment_status="PAID"))
    # Direct order for M_A2 (Headset: 3000)
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a2"].id, product_id=f["p_headset"].id, quantity=1, total_amount=Decimal("3000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview["revenue"]["total_revenue"] == Decimal("53000.00")
    assert overview["revenue"]["completed_orders"] == 2


def test_6_profit_aggregation(db_session, commerce_fixture):
    """6. Profit is calculated authoritatively (Revenue - Cost)."""
    f = commerce_fixture
    # M_A1 Laptop (50000 - 40000 = 10000 profit)
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_laptop"].id, quantity=1, total_amount=Decimal("50000.00"), status="COMPLETED", payment_status="PAID"))
    # M_A2 Headset (3000 - 2000 = 1000 profit)
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a2"].id, product_id=f["p_headset"].id, quantity=1, total_amount=Decimal("3000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview["revenue"]["total_profit"] == Decimal("11000.00")


def test_7_aov_calculation(db_session, commerce_fixture):
    """7. AOV = total commerce revenue / total completed orders."""
    f = commerce_fixture
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_mouse"].id, quantity=1, total_amount=Decimal("1500.00"), status="COMPLETED", payment_status="PAID"))
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a2"].id, product_id=f["p_headset"].id, quantity=1, total_amount=Decimal("3000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    # Total: 4500 across 2 orders -> AOV = 2250.00
    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview["revenue"]["average_order_value"] == Decimal("2250.00")


def test_8_inventory_aggregation(db_session, commerce_fixture):
    """8. Aggregates physical, reserved, and available units."""
    f = commerce_fixture
    # Laptop: 10 physical, 1 reserved -> 9 avail
    # Mouse: 55 physical, 0 reserved -> 55 avail
    # Headset: 4 physical, 0 reserved -> 4 avail
    # Total: 69 physical, 1 reserved, 68 avail
    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    assert overview["inventory"]["total_units_in_stock"] == 69
    assert overview["inventory"]["reserved_units"] == 1
    assert overview["inventory"]["available_units"] == 68


def test_9_reservation_aggregation(db_session, commerce_fixture):
    """9. Reserved inventory units are correctly tracked."""
    f = commerce_fixture
    inv_data = get_commerce_inventory_analytics(db_session, f["comm_a"].id)
    assert inv_data["reserved_units"] == 1


def test_10_low_stock_aggregation(db_session, commerce_fixture):
    """10. Correctly counts low-stock, out-of-stock, and overstocked items."""
    f = commerce_fixture
    inv_data = get_commerce_inventory_analytics(db_session, f["comm_a"].id)
    # Headset (avail=4) is low_stock; Mouse (avail=55) is overstocked
    assert inv_data["low_stock_count"] == 1
    assert inv_data["overstocked_count"] == 1
    assert inv_data["out_of_stock_count"] == 0


def test_11_negotiation_aggregation(db_session, commerce_fixture):
    """11. Aggregates negotiation sessions across commerce merchants."""
    f = commerce_fixture
    # 2 sessions for M_A1 (1 ACCEPTED, 1 REJECTED)
    db_session.add(Negotiation(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_laptop"].id, buyer_session_id="s1", status="ACCEPTED"))
    db_session.add(Negotiation(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_mouse"].id, buyer_session_id="s2", status="REJECTED"))
    # 1 session for M_A2 (1 ACCEPTED)
    db_session.add(Negotiation(id=str(uuid.uuid4()), merchant_id=f["m_a2"].id, product_id=f["p_headset"].id, buyer_session_id="s3", status="ACCEPTED"))
    db_session.commit()

    neg_data = get_commerce_negotiation_analytics(db_session, f["comm_a"].id)
    assert neg_data["total_sessions"] == 3
    assert neg_data["accepted_sessions"] == 2


def test_12_conversion_rate_calculation(db_session, commerce_fixture):
    """12. Conversion rate is calculated authoritatively from total sales / total sessions."""
    f = commerce_fixture
    neg = Negotiation(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_laptop"].id, buyer_session_id="s1", status="ACCEPTED")
    db_session.add(neg)
    db_session.add(Negotiation(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_mouse"].id, buyer_session_id="s2", status="REJECTED"))
    db_session.flush()

    # Completed order from negotiation 1
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, negotiation_id=neg.id, product_id=f["p_laptop"].id, quantity=1, total_amount=Decimal("45000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    neg_data = get_commerce_negotiation_analytics(db_session, f["comm_a"].id)
    # 1 completed sale / 2 sessions -> 50.00%
    assert neg_data["negotiation_to_sale_rate"] == Decimal("50.00")
    assert neg_data["negotiation_acceptance_rate"] == Decimal("50.00")


def test_13_growth_action_aggregation(db_session, commerce_fixture, client):
    """13. Aggregates growth actions across all merchants in commerce."""
    f = commerce_fixture
    response = client.get(f"/api/v1/commerce/{f['comm_a'].id}/growth-actions")
    assert response.status_code == 200
    data = response.json()
    assert data["commerce_id"] == f["comm_a"].id
    assert isinstance(data["actions"], list)


def test_14_growth_action_commerce_isolation(db_session, commerce_fixture, client):
    """14. Commerce A growth actions endpoint never includes actions from Commerce B."""
    f = commerce_fixture
    response = client.get(f"/api/v1/commerce/{f['comm_a'].id}/growth-actions")
    data = response.json()
    for a in data["actions"]:
        m_id = a.get("merchant_id") if isinstance(a, dict) else getattr(a, "merchant_id", None)
        if m_id:
            assert m_id in [f["m_a1"].id, f["m_a2"].id]
            assert m_id != f["m_b1"].id


def test_15_merchant_performance_breakdown(db_session, commerce_fixture):
    """15. Performance breakdown returns sorted merchant metrics."""
    f = commerce_fixture
    # M_A1 has 50000 revenue
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a1"].id, product_id=f["p_laptop"].id, quantity=1, total_amount=Decimal("50000.00"), status="COMPLETED", payment_status="PAID"))
    # M_A2 has 3000 revenue
    db_session.add(Order(id=str(uuid.uuid4()), merchant_id=f["m_a2"].id, product_id=f["p_headset"].id, quantity=1, total_amount=Decimal("3000.00"), status="COMPLETED", payment_status="PAID"))
    db_session.commit()

    perf = get_commerce_merchant_performance(db_session, f["comm_a"].id)
    assert len(perf) == 2
    # Sorted by revenue DESC -> Tech Store (M_A1) first
    assert perf[0]["merchant_id"] == f["m_a1"].id
    assert perf[0]["revenue"] == Decimal("50000.00")
    assert perf[1]["merchant_id"] == f["m_a2"].id
    assert perf[1]["revenue"] == Decimal("3000.00")


def test_16_bundle_opportunity_aggregation(db_session, commerce_fixture, client):
    """16. Bundle opportunities from all merchants are aggregated."""
    f = commerce_fixture
    response = client.get(f"/api/v1/commerce/{f['comm_a'].id}/bundle-opportunities")
    assert response.status_code == 200
    data = response.json()
    assert data["commerce_id"] == f["comm_a"].id
    assert "opportunities" in data


def test_17_cross_merchant_bundle_allowed_in_same_commerce(db_session, commerce_fixture, client):
    """17. Cross-merchant bundles within the same commerce are permitted."""
    f = commerce_fixture
    payload = {
        "name": "Cross Commerce Bundle Test",
        "product_ids": [f["p_laptop"].id, f["p_headset"].id],
        "discount_percent": 10.0
    }
    response = client.post(f"/api/v1/commerce/{f['comm_a'].id}/bundles", json=payload)
    assert response.status_code == 200
    assert response.json()["bundle_type"] == "CROSS_MERCHANT"


def test_18_cross_commerce_bundle_rejected(db_session, commerce_fixture, client):
    """18. Creating a bundle with a product from another commerce is strictly rejected."""
    f = commerce_fixture
    # p_shirt is in Commerce B; attempting to bundle in Commerce A
    payload = {
        "name": "Illegal Cross Commerce Bundle",
        "product_ids": [f["p_laptop"].id, f["p_shirt"].id],
        "discount_percent": 10.0
    }
    response = client.post(f"/api/v1/commerce/{f['comm_a'].id}/bundles", json=payload)
    assert response.status_code == 400


def test_19_bundle_order_not_double_counted(db_session, commerce_fixture):
    """19. MANDATORY TEST: Cross-merchant bundle order total is counted exactly ONCE in commerce revenue."""
    f = commerce_fixture
    # Bundle total: 4000.00 (Mouse A1: 1333.33, Headset A2: 2666.67)
    order_id = str(uuid.uuid4())
    b_order = Order(
        id=order_id,
        order_type="BUNDLE",
        bundle_id=f["b_cross"].id,
        quantity=1,
        total_amount=Decimal("4000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add(b_order)
    db_session.flush()

    # OrderItem allocations
    db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=order_id, product_id=f["p_mouse"].id, merchant_id=f["m_a1"].id, quantity=1, unit_price=Decimal("1500.00"), allocated_amount=Decimal("1333.33")))
    db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=order_id, product_id=f["p_headset"].id, merchant_id=f["m_a2"].id, quantity=1, unit_price=Decimal("3000.00"), allocated_amount=Decimal("2666.67")))
    db_session.commit()

    # Commerce-level overview
    overview = get_commerce_command_center_overview(db_session, f["comm_a"].id)
    # Commerce total revenue must be exactly 4000.00 (NOT 8000.00)!
    assert overview["revenue"]["total_revenue"] == Decimal("4000.00")
    assert overview["revenue"]["completed_orders"] == 1


def test_20_merchant_allocations_sum_to_bundle_total(db_session, commerce_fixture):
    """20. Individual merchant revenues sum to the commerce total."""
    f = commerce_fixture
    order_id = str(uuid.uuid4())
    b_order = Order(
        id=order_id,
        order_type="BUNDLE",
        bundle_id=f["b_cross"].id,
        quantity=1,
        total_amount=Decimal("4000.00"),
        status="COMPLETED",
        payment_status="PAID"
    )
    db_session.add(b_order)
    db_session.flush()

    db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=order_id, product_id=f["p_mouse"].id, merchant_id=f["m_a1"].id, quantity=1, unit_price=Decimal("1500.00"), allocated_amount=Decimal("1333.33")))
    db_session.add(OrderItem(id=str(uuid.uuid4()), order_id=order_id, product_id=f["p_headset"].id, merchant_id=f["m_a2"].id, quantity=1, unit_price=Decimal("3000.00"), allocated_amount=Decimal("2666.67")))
    db_session.commit()

    m1_overview = get_merchant_overview(db_session, f["m_a1"].id)
    m2_overview = get_merchant_overview(db_session, f["m_a2"].id)

    assert Decimal(str(m1_overview["total_revenue"])) == Decimal("1333.33")
    assert Decimal(str(m2_overview["total_revenue"])) == Decimal("2666.67")
    assert Decimal(str(m1_overview["total_revenue"])) + Decimal(str(m2_overview["total_revenue"])) == Decimal("4000.00")


def test_21_empty_metrics_return_zero(db_session, commerce_fixture):
    """21. When there are no transactions, all metrics return 0 / 0.00 safely."""
    f = commerce_fixture
    overview = get_commerce_command_center_overview(db_session, f["comm_b"].id)
    assert overview["revenue"]["total_revenue"] == Decimal("0.00")
    assert overview["revenue"]["total_orders"] == 0
    assert overview["revenue"]["total_profit"] == Decimal("0.00")
    assert overview["revenue"]["average_order_value"] == Decimal("0.00")


def test_22_percentages_do_not_return_nan(db_session, commerce_fixture):
    """22. Percentages handle zero denominators cleanly and return 0.00."""
    f = commerce_fixture
    neg = get_commerce_negotiation_analytics(db_session, f["comm_b"].id)
    assert neg["negotiation_acceptance_rate"] == Decimal("0.00")
    assert neg["negotiation_to_sale_rate"] == Decimal("0.00")
    assert neg["haggle_revenue_share"] == Decimal("0.00")


def test_23_existing_merchant_analytics_still_work(db_session, commerce_fixture, client):
    """23. Existing merchant-level analytics API endpoints continue to work without regression."""
    f = commerce_fixture
    response = client.get(f"/api/v1/merchants/{f['m_a1'].id}/analytics/overview")
    assert response.status_code == 200
    data = response.json()
    assert "total_revenue" in data
    assert "total_profit" in data
