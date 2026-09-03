"""
Idempotent Demo & Development Seeding Script
===========================================

Seeds the primary demo commerce, merchants, products, inventory, policies, and bundles.
Uses stable identifiers so repeated executions are completely idempotent and never duplicate data.
Compatible with both PostgreSQL and SQLite (uses settings.sync_database_url).
"""

import sys
import os
from decimal import Decimal

# Add backend root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.db.database import SessionLocal
from app.models import (
    Commerce,
    Merchant,
    Product,
    Inventory,
    MerchantPolicy,
    Bundle,
    BundleItem,
)


def seed() -> bool:
    if settings.ENVIRONMENT == "production":
        print("CRITICAL: Database seeding is strictly disabled in production mode. Aborting seed operation.")
        return False

    db = SessionLocal()
    try:
        print("Running idempotent database seed...")

        # 1. Primary Commerce
        COMM_ID = "comm-haggle-primary"
        comm = db.query(Commerce).filter(Commerce.id == COMM_ID).first()
        if not comm:
            comm = Commerce(id=COMM_ID, name="Haggle Commerce")
            db.add(comm)
            db.flush()
            print(f"Created Commerce: {comm.name} ({comm.id})")
        else:
            print(f"Commerce exists: {comm.name} ({comm.id})")

        # 2. Stable Demo Merchants
        merchants_data = [
            {"id": "bdeb666f-874e-4cb1-bd64-a65ff11b8b62", "name": "Tech Store", "currency": "INR"},
            {"id": "4e2c8953-2e0d-4fa6-b160-337224e3cc74", "name": "Audit Test Merchant", "currency": "INR"},
            {"id": "merch-techhub-01", "name": "TechHub", "currency": "INR"},
            {"id": "merch-acc-04", "name": "Accessories Hub", "currency": "INR"},
        ]

        for m_info in merchants_data:
            m = db.query(Merchant).filter(Merchant.id == m_info["id"]).first()
            if not m:
                m = Merchant(
                    id=m_info["id"],
                    commerce_id=COMM_ID,
                    name=m_info["name"],
                    currency=m_info["currency"],
                )
                db.add(m)
                db.flush()
                print(f"Created Merchant: {m.name} ({m.id})")

        # 3. Stable Demo Policies
        policies_data = [
            {
                "id": "pol-bdeb666f-874e-4cb1-bd64-a65ff11b8b62",
                "merchant_id": "bdeb666f-874e-4cb1-bd64-a65ff11b8b62",
                "max_discount_percent": Decimal("7.00"),
                "min_margin_percent": Decimal("18.00"),
                "max_order_value": Decimal("20000.00"),
            },
            {
                "id": "pol-4e2c8953-2e0d-4fa6-b160-337224e3cc74",
                "merchant_id": "4e2c8953-2e0d-4fa6-b160-337224e3cc74",
                "max_discount_percent": Decimal("15.00"),
                "min_margin_percent": Decimal("20.00"),
                "max_order_value": Decimal("10000.00"),
            },
            {
                "id": "pol-merch-techhub-01",
                "merchant_id": "merch-techhub-01",
                "max_discount_percent": Decimal("12.00"),
                "min_margin_percent": Decimal("15.00"),
                "max_order_value": Decimal("100000.00"),
            },
            {
                "id": "pol-merch-acc-04",
                "merchant_id": "merch-acc-04",
                "max_discount_percent": Decimal("12.00"),
                "min_margin_percent": Decimal("15.00"),
                "max_order_value": Decimal("100000.00"),
            },
        ]

        for p_info in policies_data:
            pol = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == p_info["merchant_id"]).first()
            if not pol:
                pol = MerchantPolicy(
                    id=p_info["id"],
                    merchant_id=p_info["merchant_id"],
                    max_discount_percent=p_info["max_discount_percent"],
                    min_margin_percent=p_info["min_margin_percent"],
                    max_order_value=p_info["max_order_value"],
                    negotiation_enabled=True,
                    bundle_enabled=True,
                )
                db.add(pol)
                db.flush()
                print(f"Created MerchantPolicy for {p_info['merchant_id']}")

        # 4. Stable Demo Products (including regression benchmark IDs)
        products_data = [
            {
                "id": "1a2f0ea3-e92d-4170-b39f-aa43d07207d0",
                "merchant_id": "bdeb666f-874e-4cb1-bd64-a65ff11b8b62",
                "name": "JBL Tune 770NC",
                "description": "Wireless Over-Ear ANC Headphones with 70H battery life.",
                "category": "Audio",
                "brand": "JBL",
                "price": Decimal("4799.00"),
                "cost_price": Decimal("3800.00"),
            },
            {
                "id": "76787a34-713e-4e42-98cb-14f3195c71ff",
                "merchant_id": "4e2c8953-2e0d-4fa6-b160-337224e3cc74",
                "name": "Wireless Mouse",
                "description": "Compact optical wireless mouse.",
                "category": "Accessories",
                "brand": "HaggleBasics",
                "price": Decimal("1500.00"),
                "cost_price": Decimal("800.00"),
            },
            {
                "id": "c33227b6-15ef-4b5b-a866-f14d1ce9d8b1",
                "merchant_id": "4e2c8953-2e0d-4fa6-b160-337224e3cc74",
                "name": "Audit Test Shirt",
                "description": "100% Premium cotton classic tee.",
                "category": "Apparel",
                "brand": "HaggleApparel",
                "price": Decimal("1000.00"),
                "cost_price": Decimal("600.00"),
            },
            {
                "id": "prod-pro-laptop-01",
                "merchant_id": "bdeb666f-874e-4cb1-bd64-a65ff11b8b62",
                "name": "Pro Laptop",
                "description": "High-performance laptop for developers and creators.",
                "category": "Computers",
                "brand": "ProTech",
                "price": Decimal("50000.00"),
                "cost_price": Decimal("35000.00"),
            },
            {
                "id": "prod-ergo-mouse-01",
                "merchant_id": "merch-acc-04",
                "name": "Ergo Mouse",
                "description": "Ergonomic precision wireless mouse.",
                "category": "Accessories",
                "brand": "Logi",
                "price": Decimal("1500.00"),
                "cost_price": Decimal("800.00"),
            },
        ]

        for p_info in products_data:
            p = db.query(Product).filter(Product.id == p_info["id"]).first()
            if not p:
                p = Product(
                    id=p_info["id"],
                    merchant_id=p_info["merchant_id"],
                    name=p_info["name"],
                    description=p_info["description"],
                    category=p_info["category"],
                    brand=p_info["brand"],
                    price=p_info["price"],
                    cost_price=p_info["cost_price"],
                    active=True,
                )
                db.add(p)
                db.flush()
                print(f"Created Product: {p.name} ({p.id})")
            else:
                p.price = p_info["price"]
                p.cost_price = p_info["cost_price"]
                db.flush()

        # 5. Stable Inventory
        for p_info in products_data:
            inv = db.query(Inventory).filter(Inventory.product_id == p_info["id"]).first()
            if not inv:
                inv = Inventory(
                    id=f"inv-{p_info['id']}",
                    product_id=p_info["id"],
                    quantity=30,
                    reserved_quantity=0,
                )
                db.add(inv)
                db.flush()
                print(f"Created Inventory for {p_info['name']} (qty: 30)")

        # 6. Stable Demo Bundles
        bundles_data = [
            {
                "id": "bundle-wfh-starter",
                "commerce_id": COMM_ID,
                "merchant_id": None,
                "name": "Work From Home Deal",
                "bundle_type": "CROSS_MERCHANT",
                "bundle_price": Decimal("49000.00"),
                "original_price": Decimal("51500.00"),
                "discount_percent": Decimal("4.85"),
                "items": [
                    {"product_id": "prod-pro-laptop-01", "quantity": 1},
                    {"product_id": "prod-ergo-mouse-01", "quantity": 1},
                ],
            },
            {
                "id": "bundle-audio-mouse",
                "commerce_id": COMM_ID,
                "merchant_id": None,
                "name": "Audio & Peripherals Combo",
                "bundle_type": "CROSS_MERCHANT",
                "bundle_price": Decimal("6500.00"),
                "original_price": Decimal("7199.00"),
                "discount_percent": Decimal("9.71"),
                "items": [
                    {"product_id": "1a2f0ea3-e92d-4170-b39f-aa43d07207d0", "quantity": 1},
                    {"product_id": "76787a34-713e-4e42-98cb-14f3195c71ff", "quantity": 1},
                ],
            },
        ]

        for b_info in bundles_data:
            b = db.query(Bundle).filter(Bundle.id == b_info["id"]).first()
            if not b:
                b = Bundle(
                    id=b_info["id"],
                    commerce_id=b_info["commerce_id"],
                    merchant_id=b_info["merchant_id"],
                    name=b_info["name"],
                    bundle_type=b_info["bundle_type"],
                    active=True,
                    bundle_price=b_info["bundle_price"],
                    original_price=b_info["original_price"],
                    discount_percent=b_info["discount_percent"],
                )
                db.add(b)
                db.flush()

                for idx, item in enumerate(b_info["items"]):
                    bi = BundleItem(
                        id=f"bi-{b.id}-{idx+1}",
                        bundle_id=b.id,
                        product_id=item["product_id"],
                        quantity=item["quantity"],
                    )
                    db.add(bi)
                db.flush()
                print(f"Created Bundle: {b.name} ({b.id})")

        # 7. Demo Users (Only in development/test, never in production)
        from app.core.security import hash_password
        from app.models.user import User

        if settings.ENVIRONMENT != "production":
            demo_users = [
                {
                    "email": "admin@haggle.demo",
                    "role": "COMMERCE_ADMIN",
                    "commerce_id": COMM_ID,
                    "merchant_id": None,
                },
                {
                    "email": "merchant@haggle.demo",
                    "role": "MERCHANT_USER",
                    "commerce_id": COMM_ID,
                    "merchant_id": "bdeb666f-874e-4cb1-bd64-a65ff11b8b62",
                },
                {
                    "email": "customer@haggle.demo",
                    "role": "CUSTOMER",
                    "commerce_id": None,
                    "merchant_id": None,
                },
            ]

            for u_info in demo_users:
                u = db.query(User).filter(User.email == u_info["email"]).first()
                if not u:
                    u = User(
                        email=u_info["email"],
                        hashed_password=hash_password("DemoPassword123!"),
                        role=u_info["role"],
                        commerce_id=u_info["commerce_id"],
                        merchant_id=u_info["merchant_id"],
                        is_active=True,
                    )
                    db.add(u)
                    db.flush()
                    print(f"Created Demo User: {u.email} ({u.role})")

        db.commit()
        print("Database seed completed successfully.")
        return True

    except Exception as e:
        db.rollback()
        print(f"Seed error: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
