from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.database import Base, engine

from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy
from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.audit import AuditEvent
from app.models.order import Order
from app.models.payment import Payment
from app.models.bundle import Bundle, BundleItem
from app.models.commerce import Commerce
from app.models.order_item import OrderItem
from app.models.growth_action import GrowthAction

from app.api import merchants
from app.api import products
from app.api import policies
from app.api import negotiations
from app.api import catalog
from app.api import orders
from app.api import payments
from app.api import bundles
from app.api import commerce
from app.api import checkout
from app.api import customers


# Create all database tables
Base.metadata.create_all(bind=engine)

# Auto-upgrade existing SQLite tables with new Phase 11 columns
try:
    from sqlalchemy import text
    with engine.connect() as conn:
        res = conn.execute(text("PRAGMA table_info(merchants)"))
        cols = [r[1] for r in res.fetchall()]
        if cols and "commerce_id" not in cols:
            conn.execute(text("ALTER TABLE merchants ADD COLUMN commerce_id VARCHAR"))
            conn.commit()

        res = conn.execute(text("PRAGMA table_info(bundles)"))
        cols = [r[1] for r in res.fetchall()]
        if cols:
            if "commerce_id" not in cols:
                conn.execute(text("ALTER TABLE bundles ADD COLUMN commerce_id VARCHAR"))
            if "bundle_type" not in cols:
                conn.execute(text("ALTER TABLE bundles ADD COLUMN bundle_type VARCHAR DEFAULT 'SAME_MERCHANT'"))
            conn.commit()

        res = conn.execute(text("PRAGMA table_info(orders)"))
        cols = [r[1] for r in res.fetchall()]
        if cols:
            if "order_type" not in cols:
                conn.execute(text("ALTER TABLE orders ADD COLUMN order_type VARCHAR DEFAULT 'NORMAL'"))
            if "bundle_id" not in cols:
                conn.execute(text("ALTER TABLE orders ADD COLUMN bundle_id VARCHAR"))
            if "customer_id" not in cols:
                conn.execute(text("ALTER TABLE orders ADD COLUMN customer_id VARCHAR"))
            conn.commit()
except Exception as e:
    print("Schema auto-upgrade notice:", e)

# Idempotently ensure clean primary demo commerce and merchant association
try:
    from scripts.setup_demo_commerce import setup_primary_demo_commerce
    setup_primary_demo_commerce()
except Exception as e:
    print("Primary demo commerce startup notice:", e)


app = FastAPI(
    title="Haggle",
    version="0.1.0",
    description="AI-Native Merchant Negotiation Agent"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(merchants.router)
app.include_router(products.router)
app.include_router(policies.router)
app.include_router(negotiations.router)
app.include_router(catalog.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(bundles.router)
app.include_router(commerce.router)
app.include_router(checkout.router)
app.include_router(customers.router)


@app.get("/")
def root():
    return {
        "message": "Haggle API is running"
    }


print("\n========== REGISTERED ROUTES ==========")

for route in app.routes:
    path = getattr(route, "path", getattr(route, "prefix", str(route)))
    methods = getattr(route, "methods", None)
    print(path, methods)

print("=======================================\n")