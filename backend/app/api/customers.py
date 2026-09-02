"""
Phase 13: Customer Recommendation & Savings API Endpoints
=========================================================
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.customer_recommendation import (
    CustomerRecommendationListResponse,
    CustomerSavingsResponse,
    CustomerAnalyticsResponse
)
from app.services.customer_recommendation_engine import (
    generate_customer_recommendations,
    calculate_customer_savings,
    calculate_customer_analytics
)

router = APIRouter(
    prefix="/api/v1/customers",
    tags=["customers"]
)


@router.get(
    "/{customer_id}/recommendations",
    response_model=CustomerRecommendationListResponse
)
def get_customer_recommendations_endpoint(
    customer_id: str,
    type: Optional[str] = Query(None, description="Filter by recommendation type"),
    limit: int = Query(10, ge=1, le=50, description="Max recommendations to return"),
    commerce_id: Optional[str] = Query(None, description="Commerce scope"),
    db: Session = Depends(get_db)
):
    """
    Returns personalized deterministic customer recommendations based on browsing,
    negotiations, and order history. Falls back to catalog popularity for anonymous shoppers.
    """
    recs = generate_customer_recommendations(
        db=db,
        customer_id=customer_id,
        rec_type=type,
        limit=limit,
        commerce_id=commerce_id
    )

    return {
        "customer_id": customer_id,
        "total": len(recs),
        "recommendations": recs
    }


@router.get(
    "/{customer_id}/savings",
    response_model=CustomerSavingsResponse
)
def get_customer_savings_endpoint(
    customer_id: str,
    db: Session = Depends(get_db)
):
    """
    Authoritatively calculates realized customer savings from completed negotiation
    and bundle orders.
    """
    return calculate_customer_savings(db=db, customer_id=customer_id)


@router.get(
    "/{customer_id}/analytics",
    response_model=CustomerAnalyticsResponse
)
def get_customer_analytics_endpoint(
    customer_id: str,
    db: Session = Depends(get_db)
):
    """
    Returns customer engagement metrics (total purchases, total spending, negotiation count,
    bundle orders, and total savings).
    """
    return calculate_customer_analytics(db=db, customer_id=customer_id)
