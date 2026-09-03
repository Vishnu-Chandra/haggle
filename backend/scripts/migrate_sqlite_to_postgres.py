"""
Safe Data Migration: SQLite -> PostgreSQL
=========================================

Migrates all application data from SQLite (sql_app.db) to PostgreSQL.
Preserves:
- Primary key string/UUID identifiers
- Foreign key relationships (skips orphan rows from unconstrained test runs)
- Exact Decimal/Numeric money precision (no float conversions)
- Timestamps (created_at, updated_at)
- JSON payloads and dictionaries
- Idempotent: safe to run multiple times without duplicating records
"""

import sys
import os
from decimal import Decimal

# Add backend root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models import (
    Commerce,
    Merchant,
    Product,
    Inventory,
    MerchantPolicy,
    Bundle,
    BundleItem,
    Negotiation,
    Offer,
    Order,
    OrderItem,
    Payment,
    AuditEvent,
    GrowthAction,
)

SQLITE_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sql_app.db"))
SQLITE_URL = f"sqlite:///{SQLITE_PATH}"
POSTGRES_URL = settings.sync_database_url
if "postgresql" not in POSTGRES_URL:
    POSTGRES_URL = "postgresql+psycopg://haggle:haggle@localhost:5432/haggle"


def migrate():
    if not os.path.exists(SQLITE_PATH):
        print(f"No SQLite database found at {SQLITE_PATH}. Nothing to migrate.")
        return

    print(f"Source (SQLite): {SQLITE_URL}")
    print(f"Destination (PostgreSQL): {POSTGRES_URL}")

    sqlite_engine = create_engine(SQLITE_URL, connect_args={"check_same_thread": False})
    pg_engine = create_engine(POSTGRES_URL, pool_pre_ping=True)

    SqliteSession = sessionmaker(bind=sqlite_engine)
    PgSession = sessionmaker(bind=pg_engine)

    sqlite_db = SqliteSession()
    pg_db = PgSession()

    total_migrated = 0

    try:
        # 1. Commerces
        commerces = sqlite_db.query(Commerce).all()
        for c in commerces:
            if not pg_db.query(Commerce).filter(Commerce.id == c.id).first():
                pg_db.add(Commerce(id=c.id, name=c.name, created_at=c.created_at))
                total_migrated += 1
        pg_db.commit()
        valid_commerces = set(r[0] for r in pg_db.query(Commerce.id).all())
        print(f"[Commerce] Synced {len(valid_commerces)} commerces.")

        # 2. Merchants
        merchants = sqlite_db.query(Merchant).all()
        for m in merchants:
            if not pg_db.query(Merchant).filter(Merchant.id == m.id).first():
                comm_id = m.commerce_id if m.commerce_id in valid_commerces else None
                pg_db.add(Merchant(id=m.id, commerce_id=comm_id, name=m.name, currency=m.currency, created_at=m.created_at))
                total_migrated += 1
        pg_db.commit()
        valid_merchants = set(r[0] for r in pg_db.query(Merchant.id).all())
        print(f"[Merchant] Synced {len(valid_merchants)} merchants.")

        # 3. Products
        products = sqlite_db.query(Product).all()
        for p in products:
            if p.merchant_id in valid_merchants:
                if not pg_db.query(Product).filter(Product.id == p.id).first():
                    pg_db.add(Product(
                        id=p.id,
                        merchant_id=p.merchant_id,
                        name=p.name,
                        description=p.description,
                        category=p.category,
                        brand=p.brand,
                        price=Decimal(str(p.price)),
                        cost_price=Decimal(str(p.cost_price)),
                        active=p.active,
                        created_at=p.created_at,
                        updated_at=p.updated_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        valid_products = set(r[0] for r in pg_db.query(Product.id).all())
        print(f"[Product] Synced {len(valid_products)} products.")

        # 4. Inventory
        inventory_items = sqlite_db.query(Inventory).all()
        for inv in inventory_items:
            if inv.product_id in valid_products:
                if not pg_db.query(Inventory).filter(Inventory.id == inv.id).first():
                    pg_db.add(Inventory(
                        id=inv.id,
                        product_id=inv.product_id,
                        quantity=inv.quantity,
                        reserved_quantity=inv.reserved_quantity,
                        updated_at=inv.updated_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        print(f"[Inventory] Synced {len(inventory_items)} inventory records.")

        # 5. Policies
        policies = sqlite_db.query(MerchantPolicy).all()
        for pol in policies:
            if pol.merchant_id in valid_merchants:
                if not pg_db.query(MerchantPolicy).filter(MerchantPolicy.id == pol.id).first():
                    pg_db.add(MerchantPolicy(
                        id=pol.id,
                        merchant_id=pol.merchant_id,
                        max_discount_percent=Decimal(str(pol.max_discount_percent)),
                        min_margin_percent=Decimal(str(pol.min_margin_percent)),
                        max_order_value=Decimal(str(pol.max_order_value)),
                        negotiation_enabled=pol.negotiation_enabled,
                        bundle_enabled=pol.bundle_enabled,
                        created_at=pol.created_at,
                        updated_at=pol.updated_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        print(f"[MerchantPolicy] Synced policies.")

        # 6. Bundles & BundleItems
        bundles = sqlite_db.query(Bundle).all()
        for b in bundles:
            if not pg_db.query(Bundle).filter(Bundle.id == b.id).first():
                comm_id = b.commerce_id if b.commerce_id in valid_commerces else None
                m_id = b.merchant_id if b.merchant_id in valid_merchants else None
                pg_db.add(Bundle(
                    id=b.id,
                    commerce_id=comm_id,
                    merchant_id=m_id,
                    name=b.name,
                    bundle_type=b.bundle_type,
                    active=b.active,
                    bundle_price=Decimal(str(b.bundle_price)),
                    original_price=Decimal(str(b.original_price)),
                    discount_percent=Decimal(str(b.discount_percent)),
                    created_at=b.created_at,
                    updated_at=b.updated_at
                ))
                total_migrated += 1
        pg_db.commit()
        valid_bundles = set(r[0] for r in pg_db.query(Bundle.id).all())

        bundle_items = sqlite_db.query(BundleItem).all()
        for bi in bundle_items:
            if bi.bundle_id in valid_bundles and bi.product_id in valid_products:
                if not pg_db.query(BundleItem).filter(BundleItem.id == bi.id).first():
                    pg_db.add(BundleItem(
                        id=bi.id,
                        bundle_id=bi.bundle_id,
                        product_id=bi.product_id,
                        quantity=bi.quantity
                    ))
                    total_migrated += 1
        pg_db.commit()
        print(f"[Bundle] Synced {len(valid_bundles)} bundles.")

        # 7. Negotiations & Offers
        negotiations = sqlite_db.query(Negotiation).all()
        for neg in negotiations:
            if neg.merchant_id in valid_merchants and neg.product_id in valid_products:
                if not pg_db.query(Negotiation).filter(Negotiation.id == neg.id).first():
                    pg_db.add(Negotiation(
                        id=neg.id,
                        merchant_id=neg.merchant_id,
                        product_id=neg.product_id,
                        buyer_session_id=neg.buyer_session_id,
                        status=neg.status,
                        created_at=neg.created_at,
                        updated_at=neg.updated_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        valid_negs = set(r[0] for r in pg_db.query(Negotiation.id).all())

        offers = sqlite_db.query(Offer).all()
        for off in offers:
            if off.negotiation_id in valid_negs:
                if not pg_db.query(Offer).filter(Offer.id == off.id).first():
                    pg_db.add(Offer(
                        id=off.id,
                        negotiation_id=off.negotiation_id,
                        original_price=Decimal(str(off.original_price)),
                        buyer_price=Decimal(str(off.buyer_price)),
                        offered_price=Decimal(str(off.offered_price)),
                        discount_percent=Decimal(str(off.discount_percent)) if off.discount_percent is not None else None,
                        margin_percent=Decimal(str(off.margin_percent)) if off.margin_percent is not None else None,
                        status=off.status,
                        reason=off.reason,
                        created_at=off.created_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        print(f"[Negotiation] Synced {len(valid_negs)} negotiations.")

        # 8. Orders, OrderItems, Payments
        orders = sqlite_db.query(Order).all()
        for ord in orders:
            m_id = ord.merchant_id if ord.merchant_id in valid_merchants else None
            p_id = ord.product_id if ord.product_id in valid_products else None
            b_id = ord.bundle_id if ord.bundle_id in valid_bundles else None
            n_id = ord.negotiation_id if ord.negotiation_id in valid_negs else None

            if not pg_db.query(Order).filter(Order.id == ord.id).first():
                pg_db.add(Order(
                    id=ord.id,
                    order_type=ord.order_type,
                    customer_id=ord.customer_id,
                    bundle_id=b_id,
                    negotiation_id=n_id,
                    merchant_id=m_id,
                    product_id=p_id,
                    quantity=ord.quantity,
                    unit_price=Decimal(str(ord.unit_price)) if ord.unit_price is not None else None,
                    total_amount=Decimal(str(ord.total_amount)),
                    status=ord.status,
                    payment_status=ord.payment_status,
                    created_at=ord.created_at
                ))
                total_migrated += 1
        pg_db.commit()
        valid_orders = set(r[0] for r in pg_db.query(Order.id).all())

        order_items = sqlite_db.query(OrderItem).all()
        for oi in order_items:
            if oi.order_id in valid_orders and oi.product_id in valid_products and oi.merchant_id in valid_merchants:
                if not pg_db.query(OrderItem).filter(OrderItem.id == oi.id).first():
                    pg_db.add(OrderItem(
                        id=oi.id,
                        order_id=oi.order_id,
                        product_id=oi.product_id,
                        merchant_id=oi.merchant_id,
                        quantity=oi.quantity,
                        unit_price=Decimal(str(oi.unit_price)),
                        allocated_amount=Decimal(str(oi.allocated_amount))
                    ))
                    total_migrated += 1
        pg_db.commit()

        payments = sqlite_db.query(Payment).all()
        for pay in payments:
            if pay.order_id in valid_orders:
                if not pg_db.query(Payment).filter(Payment.id == pay.id).first():
                    pg_db.add(Payment(
                        id=pay.id,
                        order_id=pay.order_id,
                        razorpay_order_id=pay.razorpay_order_id,
                        razorpay_payment_id=pay.razorpay_payment_id,
                        amount=Decimal(str(pay.amount)),
                        status=pay.status,
                        created_at=pay.created_at
                    ))
                    total_migrated += 1
        pg_db.commit()
        print(f"[Orders & Payments] Synced {len(valid_orders)} orders.")

        # 9. Audit Events
        audits = sqlite_db.query(AuditEvent).all()
        for a in audits:
            n_id = a.negotiation_id if a.negotiation_id in valid_negs else None
            o_id = a.order_id if a.order_id in valid_orders else None
            if not pg_db.query(AuditEvent).filter(AuditEvent.id == a.id).first():
                pg_db.add(AuditEvent(
                    id=a.id,
                    negotiation_id=n_id,
                    order_id=o_id,
                    event_type=a.event_type,
                    actor=a.actor,
                    payload=a.payload,
                    created_at=a.created_at
                ))
                total_migrated += 1
        pg_db.commit()

        # 10. Growth Actions
        actions = sqlite_db.query(GrowthAction).all()
        for ga in actions:
            m_id = ga.merchant_id if ga.merchant_id in valid_merchants else None
            c_id = ga.commerce_id if ga.commerce_id in valid_commerces else None
            if not pg_db.query(GrowthAction).filter(GrowthAction.id == ga.id).first():
                pg_db.add(GrowthAction(
                    id=ga.id,
                    merchant_id=m_id,
                    commerce_id=c_id,
                    type=ga.type,
                    priority=ga.priority,
                    title=ga.title,
                    summary=ga.summary,
                    reason=ga.reason,
                    status=ga.status,
                    product_ids=ga.product_ids,
                    metrics=ga.metrics,
                    recommendation=ga.recommendation,
                    estimated_impact=ga.estimated_impact,
                    ai_explanation=ga.ai_explanation,
                    dedup_key=ga.dedup_key,
                    created_at=ga.created_at,
                    updated_at=ga.updated_at
                ))
                total_migrated += 1
        pg_db.commit()

        print(f"\nMigration completed successfully! Total new records inserted: {total_migrated}")

    except Exception as e:
        pg_db.rollback()
        print(f"\nMigration error: {e}")
        raise
    finally:
        sqlite_db.close()
        pg_db.close()


if __name__ == "__main__":
    migrate()
