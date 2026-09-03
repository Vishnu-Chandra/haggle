"""
Phase: Commerce API Endpoints & Commerce Command Center
=======================================================
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.commerce import Commerce
from app.models.merchant import Merchant
from app.schemas.merchant import MerchantResponse
from app.schemas.commerce_bundle import (
    CommerceBundleResponse,
    CommerceBundleCreateRequest,
    CommerceBundleAnalyticsResponse
)
from app.schemas.commerce_command_center import (
    CommerceCommandCenterOverviewResponse,
    CommerceInventoryAnalyticsResponse,
    CommerceNegotiationAnalyticsResponse,
    MerchantPerformanceItem,
    CommerceListResponseItem
)
from app.services.commerce_bundle_service import (
    list_commerce_bundles,
    create_commerce_bundle,
    get_commerce_bundle_analytics
)
from app.services.commerce_command_center import (
    get_commerce_command_center_overview,
    get_commerce_inventory_analytics,
    get_commerce_negotiation_analytics,
    get_commerce_merchant_performance,
    get_commerce_merchants
)
from app.services.growth_action_engine import generate_merchant_growth_actions
from app.services.bundle_opportunity_engine import get_bundle_opportunities

from app.core.auth_deps import require_commerce_access

router = APIRouter(
    prefix="/api/v1/commerce",
    tags=["commerce"]
)


@router.get("/", response_model=List[CommerceListResponseItem])
def list_commerces_endpoint(db: Session = Depends(get_db)):
    """Lists all active commerces in the platform."""
    commerces = db.query(Commerce).all()
    res = []
    for c in commerces:
        m_count = db.query(Merchant).filter(Merchant.commerce_id == c.id).count()
        res.append({
            "id": c.id,
            "name": c.name,
            "merchant_count": m_count
        })
    return res


@router.get("/{commerce_id}/merchants", response_model=List[MerchantResponse])
def get_commerce_merchants_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns only merchants belonging strictly to this commerce.
    Prevents cross-commerce merchant leakage in UI dropdowns.
    """
    return get_commerce_merchants(db, commerce_id)


@router.get(
    "/{commerce_id}/command-center/overview",
    response_model=CommerceCommandCenterOverviewResponse
)
def get_commerce_command_center_overview_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns authoritative aggregated overview metrics across all merchants in this commerce.
    """
    return get_commerce_command_center_overview(db, commerce_id)


@router.get(
    "/{commerce_id}/analytics/inventory",
    response_model=CommerceInventoryAnalyticsResponse
)
def get_commerce_inventory_analytics_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns aggregated inventory metrics and per-merchant stock breakdown.
    """
    return get_commerce_inventory_analytics(db, commerce_id)


@router.get(
    "/{commerce_id}/analytics/negotiations",
    response_model=CommerceNegotiationAnalyticsResponse
)
def get_commerce_negotiation_analytics_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns aggregated negotiation performance metrics across all merchants in this commerce.
    """
    return get_commerce_negotiation_analytics(db, commerce_id)


@router.get("/{commerce_id}/bundle-opportunities")
def get_commerce_bundle_opportunities_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns detected bundle opportunities (same-merchant and cross-merchant)
    scoped strictly to merchants within this commerce.
    """
    merchants = get_commerce_merchants(db, commerce_id)
    all_opps = []
    for m in merchants:
        opps = get_bundle_opportunities(db=db, merchant_id=m.id).get("opportunities", [])
        for op in opps:
            op["merchant_id"] = m.id
            op["merchant_name"] = m.name
            all_opps.append(op)

    return {
        "commerce_id": commerce_id,
        "total_opportunities": len(all_opps),
        "opportunities": all_opps
    }


@router.get("/{commerce_id}/growth-actions")
def get_commerce_growth_actions_endpoint(
    commerce_id: str,
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns aggregated growth actions across all merchants in this commerce,
    supporting status, priority, and type filters.
    """
    commerce = db.query(Commerce).filter(Commerce.id == commerce_id).first()
    if not commerce:
        raise HTTPException(status_code=404, detail="Commerce not found")

    merchants = get_commerce_merchants(db, commerce_id)
    all_actions = []

    for m in merchants:
        m_actions = generate_merchant_growth_actions(db=db, merchant_id=m.id)
        for a in m_actions:
            setattr(a, "merchant_name", m.name)
            all_actions.append(a)

    if status:
        all_actions = [a for a in all_actions if getattr(a, "status", None) == status]
    if priority:
        all_actions = [a for a in all_actions if getattr(a, "priority", None) == priority]
    if type:
        all_actions = [a for a in all_actions if getattr(a, "type", None) == type]

    return {
        "commerce_id": commerce_id,
        "total_merchants": len(merchants),
        "total_actions": len(all_actions),
        "actions": all_actions
    }


@router.get(
    "/{commerce_id}/merchants/performance",
    response_model=List[MerchantPerformanceItem]
)
def get_commerce_merchants_performance_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """
    Returns performance breakdown (revenue, orders, profit, inventory, negotiations)
    for each merchant within this commerce.
    """
    return get_commerce_merchant_performance(db, commerce_id)


@router.get("/{commerce_id}/bundles", response_model=List[CommerceBundleResponse])
def get_commerce_bundles_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """Returns active and inactive bundles for a commerce."""
    return list_commerce_bundles(db=db, commerce_id=commerce_id)


@router.post("/{commerce_id}/bundles", response_model=CommerceBundleResponse)
def create_commerce_bundle_endpoint(
    commerce_id: str,
    request: CommerceBundleCreateRequest,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """Creates a commerce-level bundle (single or cross-merchant)."""
    return create_commerce_bundle(
        db=db,
        commerce_id=commerce_id,
        name=request.name,
        product_ids=request.product_ids,
        custom_discount_percent=request.discount_percent
    )


@router.get("/{commerce_id}/analytics/bundles", response_model=CommerceBundleAnalyticsResponse)
def get_commerce_bundle_analytics_endpoint(
    commerce_id: str,
    db: Session = Depends(get_db),
    _auth = Depends(require_commerce_access)
):
    """Returns platform/commerce owner bundle analytics."""
    return get_commerce_bundle_analytics(db=db, commerce_id=commerce_id)
