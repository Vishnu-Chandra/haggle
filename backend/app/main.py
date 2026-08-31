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

from app.api import merchants
from app.api import products
from app.api import policies
from app.api import negotiations
from app.api import catalog
from app.api import orders
from app.api import payments


# Create all database tables
Base.metadata.create_all(bind=engine)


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