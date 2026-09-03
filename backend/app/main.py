import logging
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.middleware import (
    InMemoryRateLimiterMiddleware,
    RequestLoggingAndTracingMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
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
from app.models.user import User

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
from app.api import auth
from app.api import health
logger = logging.getLogger("haggle.main")

# Validate configuration on startup
settings.validate_production_settings()

# Create database tables (development / test fallback only; production strictly uses Alembic)
if settings.ENVIRONMENT != "production":
    Base.metadata.create_all(bind=engine)

# Auto-upgrade existing SQLite tables with new Phase 11 columns (SQLite-specific)
if engine.dialect.name == "sqlite":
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

            res = conn.execute(text("PRAGMA table_info(negotiations)"))
            cols = [r[1] for r in res.fetchall()]
            if cols and "customer_id" not in cols:
                conn.execute(text("ALTER TABLE negotiations ADD COLUMN customer_id VARCHAR"))
                conn.commit()
    except Exception as e:
        logger.warning(f"Schema auto-upgrade notice: {e}")

# Idempotently ensure clean primary demo commerce and merchant association
try:
    from scripts.setup_demo_commerce import setup_primary_demo_commerce
    setup_primary_demo_commerce()
except Exception as e:
    logger.warning(f"Primary demo commerce startup notice: {e}")


app = FastAPI(
    title="Haggle",
    version="0.1.0",
    description="AI-Native Merchant Negotiation Agent",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# Parse configured CORS origins (strip whitespace and trailing slashes)
configured_origins = [o.strip().rstrip("/") for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if not configured_origins:
    configured_origins = ["http://localhost:5173"]

# 1. CORS Middleware (allows explicit origins and any *.vercel.app domain)
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins,
    allow_origin_regex=r"^https:\/\/.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# 2. Defensive Security Headers
app.add_middleware(SecurityHeadersMiddleware)

# 3. Request Logging and Tracing
app.add_middleware(RequestLoggingAndTracingMiddleware)

# 4. Request Size Limit (1MB)
app.add_middleware(RequestSizeLimitMiddleware)

# 5. In-Memory Rate Limiting
app.add_middleware(InMemoryRateLimiterMiddleware)


# Global Exception Handlers
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    # Provide concise error details without leaking internals
    clean_errors = [{"loc": err.get("loc", []), "msg": err.get("msg", ""), "type": err.get("type", "")} for err in errors]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": clean_errors}
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {exc}", exc_info=settings.DEBUG)
    if settings.DEBUG:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": str(exc)}
        )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred. Please contact support."}
    )


# Register Routers
app.include_router(health.router)
app.include_router(auth.router)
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