from fastapi import FastAPI

from app.api import merchants
from app.api import products
from app.api import policies
from app.api import negotiations
from app.api import catalog

from app.db.database import Base, engine

from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.policy import MerchantPolicy


Base.metadata.create_all(bind=engine)


app = FastAPI(
    title="Haggle",
    version="0.1.0",
    description="AI-Native Merchant Negotiation Agent"
)


app.include_router(merchants.router)
app.include_router(products.router)
app.include_router(policies.router)
app.include_router(negotiations.router)
app.include_router(catalog.router)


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