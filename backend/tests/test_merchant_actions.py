"""
Phase 10: Smart Merchant Actions & Bundle Activation Test Suite

Covers:
1. Merchant can create valid bundle.
2. Merchant cannot create bundle using another merchant's product.
3. Bundle requires at least two products.
4. Inactive product cannot be bundled.
5. Bundle policy disabled rejects creation.
6. Out-of-stock product rejects creation (HTTP 409).
7. Bundle price comes from deterministic bundle_engine.
8. Frontend bundle_price cannot override backend price.
9. Frontend total_amount cannot override backend price.
10. Bundle discount respects merchant max discount.
11. Bundle margin respects merchant minimum margin.
12. Bundle max order value is enforced.
13. Bundle creation emits BUNDLE_CREATED audit event.
14. Bundle deactivation emits BUNDLE_DEACTIVATED audit event.
15. Merchant can deactivate own bundle.
16. Merchant cannot deactivate another merchant's bundle.
17. Merchant can reactivate own bundle (emits BUNDLE_ACTIVATED).
18. Inactive bundle is correctly reported as inactive.
19. Creating a bundle does not reserve or reduce inventory.
20. Inventory quantities remain unchanged after bundle creation.
21. Unknown AI action is rejected / filtered.
22. Gemini-generated price in insights is ignored for bundle creation.
23. Gemini failure does not prevent deterministic bundle creation.
24. Merchant isolation is strictly enforced across bundles.
25. Recent merchant actions are derived from audit events.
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
from app.models.policy import MerchantPolicy
from app.models.bundle import Bundle, BundleItem
from app.models.audit import AuditEvent
from app.services import llm_service

client = TestClient(app)


@pytest.fixture
def action_setup():
    """Setup test merchants, products, inventory, and policies."""
    db = SessionLocal()
    m1_id = f"m1-act-{uuid.uuid4().hex[:8]}"
    m2_id = f"m2-act-{uuid.uuid4().hex[:8]}"

    m1 = Merchant(id=m1_id, name="Actions Merchant 1", currency="INR")
    m2 = Merchant(id=m2_id, name="Actions Merchant 2", currency="INR")
    db.add_all([m1, m2])

    p1 = Product(id=f"p1-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Action Shirt", price=Decimal("1000.00"), cost_price=Decimal("600.00"), active=True)
    p2 = Product(id=f"p2-{uuid.uuid4().hex[:8]}", merchant_id=m1_id, name="Action Mouse", price=Decimal("1500.00"), cost_price=Decimal("900.00"), active=True)
    p3 = Product(id=f"p3-{uuid.uuid4().hex[:8]}", merchant_id=m2_id, name="M2 Secret Gadget", price=Decimal("2000.00"), cost_price=Decimal("1200.00"), active=True)
    db.add_all([p1, p2, p3])

    db.add(MerchantPolicy(merchant_id=m1_id, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("18.00"), max_order_value=Decimal("50000.00"), bundle_enabled=True))
    db.add(MerchantPolicy(merchant_id=m2_id, max_discount_percent=Decimal("15.00"), min_margin_percent=Decimal("18.00"), max_order_value=Decimal("50000.00"), bundle_enabled=True))

    db.add(Inventory(product_id=p1.id, quantity=50, reserved_quantity=0))
    db.add(Inventory(product_id=p2.id, quantity=50, reserved_quantity=0))
    db.add(Inventory(product_id=p3.id, quantity=50, reserved_quantity=0))
    db.commit()

    yield {
        "m1_id": m1_id,
        "m2_id": m2_id,
        "p1_id": p1.id,
        "p2_id": p2.id,
        "p3_id": p3.id,
    }

    # Teardown
    db.query(BundleItem).delete(synchronize_session=False)
    db.query(Bundle).filter(Bundle.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(AuditEvent).filter(AuditEvent.actor == "MERCHANT").delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.product_id.in_([p1.id, p2.id, p3.id])).delete(synchronize_session=False)
    db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Product).filter(Product.merchant_id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.query(Merchant).filter(Merchant.id.in_([m1_id, m2_id])).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_1_merchant_can_create_valid_bundle(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Shirt + Mouse Combo",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Shirt + Mouse Combo"
    assert data["active"] is True
    assert Decimal(str(data["original_price"])) == Decimal("2500.00")
    assert Decimal(str(data["bundle_price"])) == Decimal("2125.00")
    assert Decimal(str(data["discount_percent"])) == Decimal("15.00")
    assert len(data["products"]) == 2


def test_2_merchant_cannot_create_bundle_using_another_merchants_product(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p3_id = action_setup["p3_id"]  # Belongs to M2

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Cross Merchant Bundle",
            "product_ids": [p1_id, p3_id]
        }
    )
    assert res.status_code == 400


def test_3_bundle_requires_at_least_two_products(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Single Product Bundle",
            "product_ids": [p1_id]
        }
    )
    assert res.status_code == 400


def test_4_inactive_product_cannot_be_bundled(action_setup):
    db = SessionLocal()
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]
    m1_id = action_setup["m1_id"]

    prod = db.query(Product).filter(Product.id == p1_id).first()
    prod.active = False
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Inactive Item Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 400


def test_5_bundle_policy_disabled_rejects_creation(action_setup):
    db = SessionLocal()
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.bundle_enabled = False
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Disabled Policy Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 400


def test_6_out_of_stock_product_rejects_creation(action_setup):
    db = SessionLocal()
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    # Set p1 to 0 available inventory
    inv = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    inv.quantity = 0
    inv.reserved_quantity = 0
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "OOS Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 409


def test_7_bundle_price_comes_from_bundle_engine(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Engine Pricing Test",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 200
    # 2500 - 15% = 2125.00
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2125.00")


def test_8_frontend_bundle_price_cannot_override_backend_price(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Tamper Bundle Price",
            "product_ids": [p1_id, p2_id],
            "bundle_price": "1.00"  # Client attempt to tamper price
        }
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2125.00")


def test_9_frontend_total_amount_cannot_override_backend_price(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Tamper Total",
            "product_ids": [p1_id, p2_id],
            "total_amount": "5.00"
        }
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2125.00")


def test_10_bundle_discount_respects_max_discount(action_setup):
    db = SessionLocal()
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.max_discount_percent = Decimal("8.00")
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Max 8% Discount Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 200
    # 2500 - 8% = 2300.00
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2300.00")
    assert Decimal(str(res.json()["discount_percent"])) == Decimal("8.00")


def test_11_bundle_margin_respects_minimum_margin(action_setup):
    db = SessionLocal()
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.min_margin_percent = Decimal("30.00")
    pol.max_discount_percent = Decimal("25.00")
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Min Margin 30% Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 200
    # Combined cost: 1500 -> 1500 / (1 - 0.3) = 2142.86
    # 25% discount floor is 1875. Margin floor 2142.86 takes precedence
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2142.86")


def test_12_bundle_max_order_value_is_enforced(action_setup):
    db = SessionLocal()
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == m1_id).first()
    pol.max_order_value = Decimal("2000.00")  # Below minimum bundle price 2125
    db.commit()
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Exceeds MOV Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 400


def test_13_bundle_creation_emits_bundle_created(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Audit Create Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    assert res.status_code == 200
    bundle_id = res.json()["bundle_id"]

    db = SessionLocal()
    audit = db.query(AuditEvent).filter(AuditEvent.event_type == "BUNDLE_CREATED").first()
    assert audit is not None
    assert audit.payload["bundle_id"] == bundle_id
    assert audit.payload["merchant_id"] == m1_id
    db.close()


def test_14_bundle_deactivation_emits_bundle_deactivated(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Deactivate Audit Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    bundle_id = create_res.json()["bundle_id"]

    patch_res = client.patch(
        f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}",
        json={"active": False}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["active"] is False

    db = SessionLocal()
    audit = db.query(AuditEvent).filter(AuditEvent.event_type == "BUNDLE_DEACTIVATED").first()
    assert audit is not None
    assert audit.payload["bundle_id"] == bundle_id
    db.close()


def test_15_merchant_can_deactivate_own_bundle(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Own Deactivate Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    bundle_id = create_res.json()["bundle_id"]

    patch_res = client.patch(
        f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}",
        json={"active": False}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["active"] is False


def test_16_merchant_cannot_deactivate_another_merchants_bundle(action_setup):
    m1_id = action_setup["m1_id"]
    m2_id = action_setup["m2_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "M1 Bundle",
            "product_ids": [p1_id, p2_id]
        }
    )
    bundle_id = create_res.json()["bundle_id"]

    # M2 attempts to deactivate M1's bundle
    patch_res = client.patch(
        f"/api/v1/merchants/{m2_id}/bundles/{bundle_id}",
        json={"active": False}
    )
    assert patch_res.status_code == 404


def test_17_merchant_can_reactivate_own_bundle(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Reactivation Test",
            "product_ids": [p1_id, p2_id]
        }
    )
    bundle_id = create_res.json()["bundle_id"]

    # Deactivate
    client.patch(f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}", json={"active": False})

    # Reactivate
    reactivate_res = client.patch(f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}", json={"active": True})
    assert reactivate_res.status_code == 200
    assert reactivate_res.json()["active"] is True

    db = SessionLocal()
    audit = db.query(AuditEvent).filter(AuditEvent.event_type == "BUNDLE_ACTIVATED").first()
    assert audit is not None
    db.close()


def test_18_inactive_bundle_is_reported_as_inactive(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "Status Check Bundle", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["bundle_id"]
    client.patch(f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}", json={"active": False})

    list_res = client.get(f"/api/v1/merchants/{m1_id}/bundles")
    assert list_res.status_code == 200
    b = next(x for x in list_res.json() if x["bundle_id"] == bundle_id)
    assert b["active"] is False


def test_19_creating_bundle_does_not_change_inventory(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    db = SessionLocal()
    inv1_before = db.query(Inventory).filter(Inventory.product_id == p1_id).first().quantity
    inv2_before = db.query(Inventory).filter(Inventory.product_id == p2_id).first().quantity
    db.close()

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "No Inv Change Bundle", "product_ids": [p1_id, p2_id]}
    )
    assert res.status_code == 200

    db = SessionLocal()
    inv1_after = db.query(Inventory).filter(Inventory.product_id == p1_id).first().quantity
    inv2_after = db.query(Inventory).filter(Inventory.product_id == p2_id).first().quantity
    db.close()

    assert inv1_before == inv1_after == 50
    assert inv2_before == inv2_after == 50


def test_20_inventory_remains_unchanged_after_bundle_creation(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "Another Bundle", "product_ids": [p1_id, p2_id]}
    )

    db = SessionLocal()
    inv1 = db.query(Inventory).filter(Inventory.product_id == p1_id).first()
    assert inv1.reserved_quantity == 0
    assert inv1.quantity == 50
    db.close()


def test_21_unknown_ai_action_is_rejected(action_setup, monkeypatch):
    """Unknown action types generated by LLM are filtered safely to None."""
    def mock_generate(prompt, **kwargs):
        return json.dumps({
            "insights": [
                {
                    "type": "GROWTH_TREND",
                    "priority": "HIGH",
                    "title": "Bad Action Test",
                    "description": "Exploit attempt",
                    "product_ids": [],
                    "action": "EXECUTE_ARBITRARY_COMMAND_DELETE_DATABASE"
                }
            ]
        })

    monkeypatch.setattr(llm_service, "generate_content", mock_generate)

    m1_id = action_setup["m1_id"]
    res = client.get(f"/api/v1/merchants/{m1_id}/insights")
    assert res.status_code == 200
    insight = res.json()["insights"][0]
    assert insight["action"] is None  # Unknown action safely rejected


def test_22_gemini_generated_price_is_ignored(action_setup):
    """Bundle creation endpoint completely ignores any Gemini suggested price."""
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={
            "name": "Ignore LLM Price",
            "product_ids": [p1_id, p2_id],
            "bundle_price": "99.99"
        }
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2125.00")


def test_23_gemini_failure_does_not_prevent_deterministic_bundle_creation(action_setup, monkeypatch):
    def fail_llm(*args, **kwargs):
        raise RuntimeError("LLM Offline")

    monkeypatch.setattr(llm_service, "generate_content", fail_llm)

    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "Deterministic Bundle", "product_ids": [p1_id, p2_id]}
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["bundle_price"])) == Decimal("2125.00")


def test_24_merchant_isolation_is_enforced(action_setup):
    m1_id = action_setup["m1_id"]
    m2_id = action_setup["m2_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "M1 Bundle", "product_ids": [p1_id, p2_id]}
    )

    res_m2 = client.get(f"/api/v1/merchants/{m2_id}/bundles")
    assert res_m2.status_code == 200
    assert len(res_m2.json()) == 0


def test_25_recent_merchant_actions_are_derived_from_audit_events(action_setup):
    m1_id = action_setup["m1_id"]
    p1_id = action_setup["p1_id"]
    p2_id = action_setup["p2_id"]

    create_res = client.post(
        f"/api/v1/merchants/{m1_id}/bundles",
        json={"name": "Audited Combo", "product_ids": [p1_id, p2_id]}
    )
    bundle_id = create_res.json()["bundle_id"]
    client.patch(f"/api/v1/merchants/{m1_id}/bundles/{bundle_id}", json={"active": False})

    res = client.get(f"/api/v1/merchants/{m1_id}/actions")
    assert res.status_code == 200
    actions = res.json()
    assert len(actions) >= 2
    action_types = [a["action_type"] for a in actions]
    assert "BUNDLE_CREATED" in action_types
    assert "BUNDLE_DEACTIVATED" in action_types
