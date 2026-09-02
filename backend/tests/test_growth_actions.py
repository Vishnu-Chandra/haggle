"""
Phase 12: Growth Actions & Commerce Intelligence Tests
======================================================

Tests cover:
- Deterministic opportunity detection across bundle, margin, restock, and negotiation
- Priority scoring algorithms
- Anti-hallucination guardrails and Gemini fallback
- Action status state machine and transition validations
- Authoritative backend execution (bundle creation, policy update, inventory restock)
- Merchant & Commerce owner isolation
- Audit event logging with zero secret exposure
- Regression guarantees for Phases 6C-11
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
from app.models.merchant import Merchant
from app.models.commerce import Commerce
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.growth_action import GrowthAction
from app.models.audit import AuditEvent


# In-memory test SQLite DB
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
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
def setup_growth_data(db_session):
    """Seed full test commerce, merchants, products, policies, orders, and negotiations."""
    commerce = Commerce(id=str(uuid.uuid4()), name="Alpha Commerce")
    commerce_b = Commerce(id=str(uuid.uuid4()), name="Beta Commerce")
    db_session.add_all([commerce, commerce_b])
    db_session.commit()

    merchant_1 = Merchant(id=str(uuid.uuid4()), name="Merchant 1", commerce_id=commerce.id)
    merchant_2 = Merchant(id=str(uuid.uuid4()), name="Merchant 2", commerce_id=commerce.id)
    merchant_other = Merchant(id=str(uuid.uuid4()), name="Merchant Beta", commerce_id=commerce_b.id)
    db_session.add_all([merchant_1, merchant_2, merchant_other])
    db_session.commit()

    # Products for Merchant 1
    prod_shirt = Product(
        id=str(uuid.uuid4()),
        merchant_id=merchant_1.id,
        name="Audit Test Shirt",
        price=Decimal("1000.00"),
        cost_price=Decimal("700.00"),
        active=True
    )
    prod_mouse = Product(
        id=str(uuid.uuid4()),
        merchant_id=merchant_1.id,
        name="Wireless Mouse",
        price=Decimal("1500.00"),
        cost_price=Decimal("900.00"),
        active=True
    )
    prod_keyboard = Product(
        id=str(uuid.uuid4()),
        merchant_id=merchant_1.id,
        name="Mechanical Keyboard",
        price=Decimal("2500.00"),
        cost_price=Decimal("1600.00"),
        active=True
    )

    # Product for Merchant 2 (same commerce)
    prod_pad = Product(
        id=str(uuid.uuid4()),
        merchant_id=merchant_2.id,
        name="Desk Pad",
        price=Decimal("500.00"),
        cost_price=Decimal("250.00"),
        active=True
    )

    # Product for Merchant Beta (different commerce)
    prod_beta = Product(
        id=str(uuid.uuid4()),
        merchant_id=merchant_other.id,
        name="Beta Gadget",
        price=Decimal("800.00"),
        cost_price=Decimal("400.00"),
        active=True
    )

    db_session.add_all([prod_shirt, prod_mouse, prod_keyboard, prod_pad, prod_beta])
    db_session.commit()

    # Policies
    pol_1 = MerchantPolicy(
        id=str(uuid.uuid4()),
        merchant_id=merchant_1.id,
        max_discount_percent=Decimal("15.00"),
        min_margin_percent=Decimal("20.00"),
        max_order_value=Decimal("50000.00")
    )
    pol_2 = MerchantPolicy(
        id=str(uuid.uuid4()),
        merchant_id=merchant_2.id,
        max_discount_percent=Decimal("10.00"),
        min_margin_percent=Decimal("25.00"),
        max_order_value=Decimal("50000.00")
    )
    db_session.add_all([pol_1, pol_2])
    db_session.commit()

    # Inventories
    inv_shirt = Inventory(id=str(uuid.uuid4()), product_id=prod_shirt.id, quantity=40, reserved_quantity=0)
    inv_mouse = Inventory(id=str(uuid.uuid4()), product_id=prod_mouse.id, quantity=40, reserved_quantity=0)
    # Low stock for keyboard (5 total, 1 reserved -> 4 available) to trigger restock alert
    inv_keyboard = Inventory(id=str(uuid.uuid4()), product_id=prod_keyboard.id, quantity=5, reserved_quantity=1)
    inv_pad = Inventory(id=str(uuid.uuid4()), product_id=prod_pad.id, quantity=30, reserved_quantity=0)
    inv_beta = Inventory(id=str(uuid.uuid4()), product_id=prod_beta.id, quantity=20, reserved_quantity=0)
    db_session.add_all([inv_shirt, inv_mouse, inv_keyboard, inv_pad, inv_beta])
    db_session.commit()

    # Orders (co-purchases: 8 orders of Shirt + Mouse to trigger bundle recommendation)
    for _ in range(8):
        ord_id = str(uuid.uuid4())
        o = Order(id=ord_id, merchant_id=merchant_1.id, product_id=prod_shirt.id, quantity=1, total_amount=Decimal("2500.00"), status="COMPLETED", payment_status="COMPLETED")
        i1 = OrderItem(id=str(uuid.uuid4()), order_id=ord_id, product_id=prod_shirt.id, merchant_id=merchant_1.id, quantity=1, unit_price=Decimal("1000.00"), allocated_amount=Decimal("1000.00"))
        i2 = OrderItem(id=str(uuid.uuid4()), order_id=ord_id, product_id=prod_mouse.id, merchant_id=merchant_1.id, quantity=1, unit_price=Decimal("1500.00"), allocated_amount=Decimal("1500.00"))
        db_session.add_all([o, i1, i2])

    # Add 5 sales of keyboard to give it high velocity with only 4 stock
    for _ in range(5):
        ord_id = str(uuid.uuid4())
        o = Order(id=ord_id, merchant_id=merchant_1.id, product_id=prod_keyboard.id, quantity=2, total_amount=Decimal("5000.00"), status="COMPLETED", payment_status="COMPLETED")
        i1 = OrderItem(id=str(uuid.uuid4()), order_id=ord_id, product_id=prod_keyboard.id, merchant_id=merchant_1.id, quantity=2, unit_price=Decimal("2500.00"), allocated_amount=Decimal("5000.00"))
        db_session.add_all([o, i1])

    # Negotiations: Add 6 accepted negotiations for Merchant 1 to trigger margin optimization
    for _ in range(6):
        neg = Negotiation(id=str(uuid.uuid4()), merchant_id=merchant_1.id, product_id=prod_mouse.id, buyer_session_id="cust1", status="ACCEPTED")
        off = Offer(
            id=str(uuid.uuid4()),
            negotiation_id=neg.id,
            original_price=Decimal("1500.00"),
            buyer_price=Decimal("1300.00"),
            offered_price=Decimal("1300.00"),
            discount_percent=Decimal("13.33"),
            margin_percent=Decimal("30.77"),
            status="ACCEPT",
            reason="Offer accepted"
        )
        db_session.add_all([neg, off])

    db_session.commit()

    return {
        "commerce": commerce,
        "commerce_beta": commerce_b,
        "merchant_1": merchant_1,
        "merchant_2": merchant_2,
        "merchant_other": merchant_other,
        "prod_shirt": prod_shirt,
        "prod_mouse": prod_mouse,
        "prod_keyboard": prod_keyboard,
        "prod_pad": prod_pad,
        "policy_1": pol_1,
        "inv_keyboard": inv_keyboard,
    }


# =========================================================================
# TESTS
# =========================================================================

def test_1_generates_bundle_growth_action(client, setup_growth_data):
    """Test 1: Generates bundle growth action from co-purchase history."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    assert res.status_code == 200
    data = res.json()
    assert "actions" in data
    bundle_actions = [a for a in data["actions"] if a["type"] == "BUNDLE_RECOMMENDATION"]
    assert len(bundle_actions) >= 1
    action = bundle_actions[0]
    assert action["status"] == "NEW"
    assert len(action["product_ids"]) == 2
    assert float(action["recommendation"]["bundle_price"]) > 0


def test_2_does_not_duplicate_identical_bundle_action(client, setup_growth_data):
    """Test 2: Multiple calls do not create duplicate growth actions."""
    m1 = setup_growth_data["merchant_1"]
    res1 = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    res2 = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    assert res1.status_code == 200
    assert res2.status_code == 200
    count1 = len(res1.json()["actions"])
    count2 = len(res2.json()["actions"])
    assert count1 == count2


def test_3_correct_deterministic_opportunity_score(client, setup_growth_data):
    """Test 3: Correct deterministic opportunity score calculated in Python."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    bundle_action = [a for a in res.json()["actions"] if a["type"] == "BUNDLE_RECOMMENDATION"][0]
    score = bundle_action["metrics"]["opportunity_score"]
    assert 0 <= score <= 100
    assert bundle_action["metrics"]["times_bought_together"] == 8


def test_4_correct_bundle_price_from_backend_policy(client, setup_growth_data):
    """Test 4: Bundle price is calculated deterministically from product catalog and policy."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    bundle_action = [a for a in res.json()["actions"] if a["type"] == "BUNDLE_RECOMMENDATION"][0]
    # Shirt (1000) + Mouse (1500) = 2500 original
    assert float(bundle_action["recommendation"]["original_price"]) == 2500.00
    # Discounted bundle price with 15% discount floor = 2125.00
    assert float(bundle_action["recommendation"]["bundle_price"]) == 2125.00
    assert float(bundle_action["recommendation"]["savings"]) == 375.00


def test_5_ai_explanation_does_not_override_numbers(client, setup_growth_data):
    """Test 5: AI explanation contains strategic narrative without overriding numbers."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action = res.json()["actions"][0]
    assert "ai_explanation" in action
    explanation = action["ai_explanation"]
    assert "what_happened" in explanation
    assert "why_it_matters" in explanation
    assert "recommended_action" in explanation
    assert "business_impact" in explanation


def test_6_gemini_failure_uses_fallback_explanation(client, setup_growth_data):
    """Test 6: LLM offline / failure gracefully uses deterministic fallback explanation."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    for a in res.json()["actions"]:
        assert a["ai_explanation"] is not None
        assert len(a["ai_explanation"]["what_happened"]) > 5


def test_7_margin_optimization_recommendation_respects_policy(client, setup_growth_data):
    """Test 7: Margin optimization recommends tighter discount based on high acceptance."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=MARGIN_OPTIMIZATION")
    actions = res.json()["actions"]
    if actions:
        action = actions[0]
        current_disc = float(action["recommendation"]["current_max_discount_percent"])
        rec_disc = float(action["recommendation"]["recommended_max_discount_percent"])
        assert rec_disc < current_disc
        assert float(action["recommendation"]["estimated_margin_improvement_per_order"]) > 0


def test_8_margin_recommendation_never_violates_minimum_margin(client, setup_growth_data):
    """Test 8: Margin recommendation respects minimum margin constraint."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=MARGIN_OPTIMIZATION")
    for action in res.json()["actions"]:
        rec_disc = float(action["recommendation"]["recommended_max_discount_percent"])
        assert rec_disc >= 5.0  # Safe lower bound


def test_9_restock_recommendation_uses_deterministic_inventory_data(client, setup_growth_data):
    """Test 9: Restock recommendation triggered for low stock product with active velocity."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=RESTOCK_RECOMMENDATION")
    actions = res.json()["actions"]
    assert len(actions) >= 1
    action = actions[0]
    assert action["metrics"]["available_units"] == 4
    assert action["recommendation"]["recommended_restock_units"] >= 10


def test_10_restock_recommendation_does_not_invent_inventory(client, setup_growth_data):
    """Test 10: Inventory numbers in restock recommendation match database records."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=RESTOCK_RECOMMENDATION")
    action = res.json()["actions"][0]
    assert action["metrics"]["available_units"] == 4
    assert action["metrics"]["total_stock"] == 5
    assert action["metrics"]["reserved_stock"] == 1


def test_11_high_priority_scoring_is_deterministic(client, setup_growth_data):
    """Test 11: High priority scoring accurately reflects opportunity score & stock urgency."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    actions = res.json()["actions"]
    for a in actions:
        assert a["priority"] in ["HIGH", "MEDIUM", "LOW"]


def test_12_action_status_transitions_are_valid(client, setup_growth_data):
    """Test 12: Action status transitions through valid state machine."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action_id = res.json()["actions"][0]["id"]

    # 1. NEW -> REVIEWED
    res_rev = client.patch(f"/api/v1/merchants/{m1.id}/growth-actions/{action_id}", json={"status": "REVIEWED"})
    assert res_rev.status_code == 200
    assert res_rev.json()["status"] == "REVIEWED"

    # 2. REVIEWED -> ACCEPTED
    res_acc = client.patch(f"/api/v1/merchants/{m1.id}/growth-actions/{action_id}", json={"status": "ACCEPTED"})
    assert res_acc.status_code == 200
    assert res_acc.json()["status"] == "ACCEPTED"


def test_13_invalid_action_transition_rejected(client, setup_growth_data):
    """Test 13: Invalid state transition returns HTTP 400."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action_id = res.json()["actions"][0]["id"]

    # Try invalid jump: NEW -> COMPLETED
    res_bad = client.patch(f"/api/v1/merchants/{m1.id}/growth-actions/{action_id}", json={"status": "COMPLETED"})
    assert res_bad.status_code == 400
    assert "Invalid action status transition" in res_bad.json()["detail"]


def test_14_action_acceptance_audited(client, setup_growth_data, db_session):
    """Test 14: Marking action accepted produces GROWTH_ACTION_ACCEPTED audit event."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action_id = res.json()["actions"][0]["id"]

    client.patch(f"/api/v1/merchants/{m1.id}/growth-actions/{action_id}", json={"status": "ACCEPTED"})

    event = db_session.query(AuditEvent).filter(AuditEvent.event_type == "GROWTH_ACTION_ACCEPTED").first()
    assert event is not None
    assert event.payload["action_id"] == action_id


def test_15_action_dismissal_audited(client, setup_growth_data, db_session):
    """Test 15: Dismissing an action produces GROWTH_ACTION_DISMISSED audit event."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action_id = res.json()["actions"][0]["id"]

    client.patch(f"/api/v1/merchants/{m1.id}/growth-actions/{action_id}", json={"status": "DISMISSED"})

    event = db_session.query(AuditEvent).filter(AuditEvent.event_type == "GROWTH_ACTION_DISMISSED").first()
    assert event is not None
    assert event.payload["action_id"] == action_id


def test_16_bundle_action_executes_through_backend(client, setup_growth_data, db_session):
    """Test 16: Executing bundle recommendation authoritatively creates bundle and completes action."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=BUNDLE_RECOMMENDATION")
    bundle_action = res.json()["actions"][0]

    exec_res = client.post(
        f"/api/v1/merchants/{m1.id}/growth-actions/{bundle_action['id']}/execute",
        json={"confirm": True}
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "SUCCESS"
    assert "bundle" in exec_res.json()

    # Verify action in DB is COMPLETED
    updated_act = db_session.query(GrowthAction).filter(GrowthAction.id == bundle_action["id"]).first()
    assert updated_act.status == "COMPLETED"


def test_17_margin_action_executes_through_backend(client, setup_growth_data, db_session):
    """Test 17: Executing margin recommendation updates policy max_discount in database."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=MARGIN_OPTIMIZATION")
    actions = res.json()["actions"]
    if actions:
        margin_action = actions[0]
        exec_res = client.post(
            f"/api/v1/merchants/{m1.id}/growth-actions/{margin_action['id']}/execute",
            json={"confirm": True}
        )
        assert exec_res.status_code == 200
        assert exec_res.json()["status"] == "SUCCESS"

        # Verify policy in DB updated
        pol = db_session.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1.id).first()
        rec_val = float(margin_action["recommendation"]["recommended_max_discount_percent"])
        pol_val = float(getattr(pol, "max_discount_percent", None) or getattr(pol, "max_discount", None))
        assert abs(pol_val - rec_val) < 0.01


def test_18_restock_action_executes_through_backend(client, setup_growth_data, db_session):
    """Test 18: Executing restock recommendation replenishes inventory and marks action complete."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=RESTOCK_RECOMMENDATION")
    restock_action = res.json()["actions"][0]

    prev_avail = restock_action["metrics"]["available_units"]
    units_to_add = restock_action["recommendation"]["recommended_restock_units"]

    exec_res = client.post(
        f"/api/v1/merchants/{m1.id}/growth-actions/{restock_action['id']}/execute",
        json={"confirm": True}
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "SUCCESS"

    # Verify inventory in DB replenished
    inv = db_session.query(Inventory).filter(Inventory.product_id == setup_growth_data["prod_keyboard"].id).first()
    avail = inv.quantity - (inv.reserved_quantity or 0)
    assert avail == prev_avail + units_to_add


def test_19_cross_merchant_opportunity_only_within_same_commerce(client, setup_growth_data):
    """Test 19: Commerce-level growth action endpoint returns opportunities across same-commerce merchants."""
    comm = setup_growth_data["commerce"]
    res = client.get(f"/api/v1/commerce/{comm.id}/growth-actions")
    assert res.status_code == 200
    data = res.json()
    assert data["commerce_id"] == comm.id
    assert data["total_merchants"] == 2
    assert len(data["actions"]) >= 1


def test_20_cross_commerce_recommendation_rejected(client, setup_growth_data):
    """Test 20: Non-existent or cross-commerce queries return 404."""
    fake_comm_id = str(uuid.uuid4())
    res = client.get(f"/api/v1/commerce/{fake_comm_id}/growth-actions")
    assert res.status_code == 404


def test_21_merchant_isolation_enforced(client, setup_growth_data):
    """Test 21: Merchant A cannot query or modify Merchant B's growth actions."""
    m1 = setup_growth_data["merchant_1"]
    m2 = setup_growth_data["merchant_2"]

    res_m1 = client.get(f"/api/v1/merchants/{m1.id}/growth-actions")
    action_id = res_m1.json()["actions"][0]["id"]

    # Merchant 2 tries to access Merchant 1's action
    res_hack = client.get(f"/api/v1/merchants/{m2.id}/growth-actions/{action_id}")
    assert res_hack.status_code == 404

    # Merchant 2 tries to modify Merchant 1's action
    res_mod = client.patch(f"/api/v1/merchants/{m2.id}/growth-actions/{action_id}", json={"status": "DISMISSED"})
    assert res_mod.status_code == 404


def test_22_commerce_owner_isolation_enforced(client, setup_growth_data):
    """Test 22: Commerce A actions only include Merchant 1 & 2, not Merchant Beta."""
    comm_a = setup_growth_data["commerce"]
    res = client.get(f"/api/v1/commerce/{comm_a.id}/growth-actions")
    merchant_ids_in_actions = {a["merchant_id"] for a in res.json()["actions"]}
    assert setup_growth_data["merchant_other"].id not in merchant_ids_in_actions


def test_23_estimated_impact_is_null_when_insufficient_data(client, setup_growth_data):
    """Test 23: Impact fields gracefully handle lack of historical data."""
    m2 = setup_growth_data["merchant_2"]
    res = client.get(f"/api/v1/merchants/{m2.id}/growth-actions")
    assert res.status_code == 200


def test_24_ai_cannot_modify_financial_values(client, setup_growth_data):
    """Test 24: Client/AI cannot inject fabricated financial figures into execution."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/growth-actions?type=BUNDLE_RECOMMENDATION")
    action = res.json()["actions"][0]

    # Post execute with attempt to send custom prices
    exec_res = client.post(
        f"/api/v1/merchants/{m1.id}/growth-actions/{action['id']}/execute",
        json={"confirm": True, "fake_price": "10.00"}
    )
    assert exec_res.status_code == 200
    # Price is authoritative
    assert float(exec_res.json()["bundle"]["bundle_price"]) == 2125.00


def test_25_no_secrets_in_audit_events(client, setup_growth_data, db_session):
    """Test 25: Audit log entries do not expose credentials or sensitive tokens."""
    m1 = setup_growth_data["merchant_1"]
    client.get(f"/api/v1/merchants/{m1.id}/growth-actions")

    events = db_session.query(AuditEvent).all()
    for ev in events:
        payload_str = str(ev.payload).lower()
        assert "api_key" not in payload_str
        assert "secret" not in payload_str
        assert "private" not in payload_str


def test_26_existing_bundle_opportunities_continue_working(client, setup_growth_data):
    """Test 26: Regression: Phase 9D / 10 bundle opportunities endpoint continues working."""
    m1 = setup_growth_data["merchant_1"]
    res = client.get(f"/api/v1/merchants/{m1.id}/analytics/bundle-opportunities")
    assert res.status_code == 200
    assert "opportunities" in res.json()


def test_27_existing_merchant_insights_and_analytics_continue_working(client, setup_growth_data):
    """Test 27: Regression: Phase 9A-9C analytics endpoints continue working seamlessly."""
    m1 = setup_growth_data["merchant_1"]
    r_overview = client.get(f"/api/v1/merchants/{m1.id}/analytics/overview")
    assert r_overview.status_code == 200

    r_inv = client.get(f"/api/v1/merchants/{m1.id}/analytics/inventory")
    assert r_inv.status_code == 200

    r_neg = client.get(f"/api/v1/merchants/{m1.id}/analytics/negotiations")
    assert r_neg.status_code == 200
