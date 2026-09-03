from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.auth_deps import require_merchant_access
from app.db.database import get_db
from app.models.merchant import Merchant
from app.schemas.merchant import MerchantCreate, MerchantResponse
from app.schemas.merchant_analytics import (
    MerchantOverviewResponse,
    ProductPerformanceItem,
    RecentOrderItem,
    NegotiationAnalyticsResponse
)
from app.schemas.inventory_analytics import (
    MerchantInventoryAnalyticsResponse,
    ProductInventoryReportItem
)
from app.schemas.bundle_opportunity import (
    BundleOpportunitiesResponse,
    MerchantInsightsResponse
)
from app.schemas.bundle import (
    BundleCreateRequest,
    BundleUpdateRequest,
    BundleResponse,
    MerchantActionItem
)
from app.schemas.growth_action import (
    GrowthActionResponse,
    GrowthActionStatusUpdate,
    GrowthActionSummary,
    GrowthActionListResponse,
    GrowthActionExecuteRequest,
)
from app.models.growth_action import GrowthAction
from app.services.merchant_analytics import (
    get_merchant_overview as calculate_merchant_overview,
    get_product_performance as calculate_product_performance,
    get_recent_orders as calculate_recent_orders,
    get_negotiation_analytics as calculate_negotiation_analytics
)
from app.services.inventory_analytics import (
    get_merchant_inventory_analytics as calculate_inventory_analytics,
    get_low_stock_products as calculate_low_stock_products,
    get_restock_priority_products as calculate_restock_priority_products
)
from app.services.bundle_opportunity_engine import (
    get_bundle_opportunities as calculate_bundle_opportunities
)
from app.services.merchant_insight_service import (
    get_merchant_insights as calculate_merchant_insights
)
from app.services.bundle_service import (
    create_merchant_bundle as process_create_bundle,
    list_merchant_bundles as process_list_bundles,
    update_merchant_bundle as process_update_bundle,
    get_merchant_recent_actions as process_recent_actions
)
from app.services.growth_action_engine import (
    generate_merchant_growth_actions,
    update_growth_action_status,
    execute_growth_action,
)



router = APIRouter(
    prefix="/api/v1/merchants",
    tags=["merchants"]
)


# ---------------------------------------------------------
# GET ALL MERCHANTS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[MerchantResponse]
)
def list_merchants(
    db: Session = Depends(get_db)
):
    """
    Get all merchants.
    """
    merchants = (
        db.query(Merchant)
        .order_by(Merchant.created_at.desc())
        .all()
    )

    return merchants


# ---------------------------------------------------------
# GET SINGLE MERCHANT
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}",
    response_model=MerchantResponse
)
def get_merchant(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Get a merchant by ID.
    """

    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )

    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return merchant


# ---------------------------------------------------------
# CREATE MERCHANT
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=MerchantResponse,
    status_code=201
)
def create_merchant(
    merchant_data: MerchantCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new merchant.
    """

    existing_merchant = (
        db.query(Merchant)
        .filter(
            Merchant.email == merchant_data.email
        )
        .first()
    )

    if existing_merchant:
        raise HTTPException(
            status_code=409,
            detail="Merchant with this email already exists"
        )

    merchant = Merchant(
        name=merchant_data.name,
        email=merchant_data.email,
        currency=merchant_data.currency.upper()
    )

    db.add(merchant)
    db.commit()
    db.refresh(merchant)

    return merchant


# ---------------------------------------------------------
# MERCHANT ANALYTICS: OVERVIEW
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/overview",
    response_model=MerchantOverviewResponse
)
def get_merchant_overview_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns deterministic financial, order, and negotiation metrics for the merchant.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    overview = calculate_merchant_overview(db, merchant_id)
    return overview


# ---------------------------------------------------------
# MERCHANT ANALYTICS: PRODUCT PERFORMANCE
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/products",
    response_model=list[ProductPerformanceItem]
)
def get_product_performance_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns performance metrics for each product owned by the merchant, sorted by revenue descending.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    products = calculate_product_performance(db, merchant_id)
    return products


# ---------------------------------------------------------
# MERCHANT ANALYTICS: RECENT ORDERS
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/orders",
    response_model=list[RecentOrderItem]
)
def get_recent_orders_endpoint(
    merchant_id: str,
    limit: int = 20,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns recent merchant orders sorted newest first, without exposing secrets.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    orders = calculate_recent_orders(db, merchant_id, limit=limit)
    return orders


# ---------------------------------------------------------
# MERCHANT ANALYTICS: NEGOTIATIONS DEEP DIVE
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/negotiations",
    response_model=NegotiationAnalyticsResponse
)
def get_negotiation_analytics_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns deep-dive negotiation funnel, realized Haggle revenue/profit, discount analytics,
    normal vs negotiated comparison, and product-level negotiation conversion metrics.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_negotiation_analytics(db, merchant_id)


# ---------------------------------------------------------
# MERCHANT ANALYTICS: INVENTORY INTELLIGENCE
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/inventory",
    response_model=MerchantInventoryAnalyticsResponse
)
def get_inventory_analytics_endpoint(
    merchant_id: str,
    days: int = 30,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns complete inventory intelligence including sales velocity, stock cover days/weeks,
    restock urgency, and demand-inventory alignment.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_inventory_analytics(db, merchant_id, analysis_period_days=days)


@router.get(
    "/{merchant_id}/analytics/inventory/low-stock",
    response_model=list[ProductInventoryReportItem]
)
def get_low_stock_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns only low stock, critical, and out-of-stock products for the merchant.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_low_stock_products(db, merchant_id)


@router.get(
    "/{merchant_id}/analytics/inventory/restock-priority",
    response_model=list[ProductInventoryReportItem]
)
def get_restock_priority_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns products requiring urgent restock (HIGH and MEDIUM priority).
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_restock_priority_products(db, merchant_id)


# ---------------------------------------------------------
# MERCHANT ANALYTICS: BUNDLE OPPORTUNITIES (DETERMINISTIC)
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/analytics/bundle-opportunities",
    response_model=BundleOpportunitiesResponse
)
def get_bundle_opportunities_endpoint(
    merchant_id: str,
    min_co_purchases: int = 3,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns detected bundle opportunities based on frequent co-purchases,
    inventory availability, and deterministic bundle policy pricing.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_bundle_opportunities(
        db, merchant_id, min_co_purchases=min_co_purchases
    )


# ---------------------------------------------------------
# MERCHANT INSIGHTS: AI STRATEGIC GROWTH & FALLBACK
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/insights",
    response_model=MerchantInsightsResponse
)
def get_merchant_insights_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns structured AI business explanations and growth recommendations
    with authoritative deterministic fallbacks.
    """
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )
    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return calculate_merchant_insights(db, merchant_id)


# ---------------------------------------------------------
# MERCHANT BUNDLES & ACTIONS (PHASE 10)
# ---------------------------------------------------------

@router.post(
    "/{merchant_id}/bundles",
    response_model=BundleResponse
)
def create_bundle_endpoint(
    merchant_id: str,
    request: BundleCreateRequest,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Creates an authoritative merchant bundle with deterministic policy pricing.
    """
    return process_create_bundle(
        db=db,
        merchant_id=merchant_id,
        name=request.name,
        product_ids=request.product_ids
    )


@router.get(
    "/{merchant_id}/bundles",
    response_model=list[BundleResponse]
)
def list_bundles_endpoint(
    merchant_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns all active and inactive bundles belonging to the merchant.
    """
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")
    return process_list_bundles(db=db, merchant_id=merchant_id)


@router.patch(
    "/{merchant_id}/bundles/{bundle_id}",
    response_model=BundleResponse
)
def update_bundle_endpoint(
    merchant_id: str,
    bundle_id: str,
    request: BundleUpdateRequest,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Activates, deactivates, or updates a merchant bundle.
    """
    return process_update_bundle(
        db=db,
        merchant_id=merchant_id,
        bundle_id=bundle_id,
        active=request.active,
        name=request.name
    )


@router.get(
    "/{merchant_id}/actions",
    response_model=list[MerchantActionItem]
)
def get_merchant_actions_endpoint(
    merchant_id: str,
    limit: int = 20,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns recent merchant actions derived from AuditEvents.
    """
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")
    return process_recent_actions(db=db, merchant_id=merchant_id, limit=limit)


# ---------------------------------------------------------
# PHASE 12: GROWTH ACTION CENTER
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}/growth-actions",
    response_model=GrowthActionListResponse
)
def get_growth_actions_endpoint(
    merchant_id: str,
    status: str = None,
    priority: str = None,
    type: str = None,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Generates and returns deterministic Growth Actions for the merchant
    with filtering support on status, priority, and type.
    """
    actions = generate_merchant_growth_actions(db=db, merchant_id=merchant_id)

    # Calculate summary KPIs across all active/non-dismissed actions
    total_count = len(actions)
    high_prio_count = sum(1 for a in actions if a.priority == "HIGH" and a.status not in ["DISMISSED", "COMPLETED"])
    bundle_count = sum(1 for a in actions if a.type == "BUNDLE_RECOMMENDATION" and a.status not in ["DISMISSED", "COMPLETED"])
    margin_count = sum(1 for a in actions if a.type == "MARGIN_OPTIMIZATION" and a.status not in ["DISMISSED", "COMPLETED"])
    restock_count = sum(1 for a in actions if a.type == "RESTOCK_RECOMMENDATION" and a.status not in ["DISMISSED", "COMPLETED"])
    neg_count = sum(1 for a in actions if a.type == "NEGOTIATION_OPTIMIZATION" and a.status not in ["DISMISSED", "COMPLETED"])

    # Apply filters if requested
    filtered_actions = actions
    if status:
        filtered_actions = [a for a in filtered_actions if a.status.upper() == status.upper()]
    if priority:
        filtered_actions = [a for a in filtered_actions if a.priority.upper() == priority.upper()]
    if type:
        filtered_actions = [a for a in filtered_actions if a.type.upper() == type.upper()]

    summary = GrowthActionSummary(
        total_actions=total_count,
        high_priority=high_prio_count,
        bundle_opportunities=bundle_count,
        margin_opportunities=margin_count,
        restock_alerts=restock_count,
        negotiation_opportunities=neg_count,
        estimated_revenue_potential=None,
        estimated_profit_potential=None,
    )

    return GrowthActionListResponse(
        merchant_id=merchant_id,
        summary=summary,
        actions=filtered_actions
    )


@router.get(
    "/{merchant_id}/growth-actions/{action_id}",
    response_model=GrowthActionResponse
)
def get_single_growth_action_endpoint(
    merchant_id: str,
    action_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Returns complete details of a single Growth Action.
    """
    action = (
        db.query(GrowthAction)
        .filter(GrowthAction.id == action_id, GrowthAction.merchant_id == merchant_id)
        .first()
    )
    if not action:
        raise HTTPException(status_code=404, detail="Growth action not found")
    return action


@router.patch(
    "/{merchant_id}/growth-actions/{action_id}",
    response_model=GrowthActionResponse
)
def update_growth_action_status_endpoint(
    merchant_id: str,
    action_id: str,
    request: GrowthActionStatusUpdate,
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Updates growth action status (e.g. REVIEWED, ACCEPTED, DISMISSED).
    """
    return update_growth_action_status(
        db=db,
        merchant_id=merchant_id,
        action_id=action_id,
        new_status=request.status.upper()
    )


@router.post(
    "/{merchant_id}/growth-actions/{action_id}/execute"
)
def execute_growth_action_endpoint(
    merchant_id: str,
    action_id: str,
    request: GrowthActionExecuteRequest = GrowthActionExecuteRequest(confirm=True),
    db: Session = Depends(get_db),
    _auth = Depends(require_merchant_access)
):
    """
    Authoritatively executes the recommended growth action on backend state.
    """
    return execute_growth_action(
        db=db,
        merchant_id=merchant_id,
        action_id=action_id,
        confirm=request.confirm,
        custom_name=request.custom_name
    )