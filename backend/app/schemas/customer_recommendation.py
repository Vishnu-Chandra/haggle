"""
Phase 13: Customer Recommendation & Savings Schemas
===================================================
"""

from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class CustomerRecommendation(BaseModel):
    id: str
    type: str  # PRODUCT_RECOMMENDATION, BUNDLE_RECOMMENDATION, FREQUENTLY_BOUGHT_TOGETHER, HAGGLE_OPPORTUNITY, BETTER_DEAL, SIMILAR_PRODUCT
    product_id: Optional[str] = None
    bundle_id: Optional[str] = None
    score: float = Field(ge=0.0, le=100.0)
    reason_code: str
    title: str
    summary: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    explanation: Optional[str] = None


class CustomerRecommendationListResponse(BaseModel):
    customer_id: str
    total: int
    recommendations: List[CustomerRecommendation]


class CustomerSavingsHistoryItem(BaseModel):
    order_id: str
    deal_type: str  # NEGOTIATED_DEAL, BUNDLE_DEAL, NORMAL
    title: str
    original_price: str
    paid_amount: str
    saved_amount: str
    created_at: Optional[str] = None


class CustomerSavingsResponse(BaseModel):
    customer_id: str
    negotiation_savings: str
    bundle_savings: str
    total_savings: str
    negotiated_orders: int
    bundle_orders: int
    history: List[CustomerSavingsHistoryItem] = Field(default_factory=list)


class CustomerAnalyticsResponse(BaseModel):
    customer_id: str
    total_purchases: int
    total_spending: str
    negotiation_count: int
    accepted_negotiations: int
    bundle_purchases: int
    total_savings: str


class ProductContextRecommendationsResponse(BaseModel):
    product_id: str
    frequently_bought_together: List[CustomerRecommendation] = Field(default_factory=list)
    available_bundles: List[CustomerRecommendation] = Field(default_factory=list)
    similar_products: List[CustomerRecommendation] = Field(default_factory=list)
    haggle_opportunity: Optional[CustomerRecommendation] = None
    better_deal: Optional[CustomerRecommendation] = None
