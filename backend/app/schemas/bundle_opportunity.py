from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class ProductSummary(BaseModel):
    id: str
    name: str
    price: Decimal
    cost_price: Decimal

    model_config = ConfigDict(from_attributes=True)


class BundleOpportunityItem(BaseModel):
    product_a: ProductSummary
    product_b: ProductSummary
    times_bought_together: int
    original_total: Decimal
    suggested_bundle_price: Decimal
    discount_percent: Decimal
    savings: Decimal
    margin_percent: Decimal
    opportunity_score: Decimal
    status: str
    reason: str

    model_config = ConfigDict(from_attributes=True)


class BundleOpportunitiesResponse(BaseModel):
    merchant_id: str
    min_co_purchases: int
    total_opportunities: int
    opportunities: List[BundleOpportunityItem]

    model_config = ConfigDict(from_attributes=True)


class MerchantInsightItem(BaseModel):
    type: str
    priority: str
    title: str
    description: str
    product_ids: List[str] = []
    action: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class MerchantInsightsResponse(BaseModel):
    merchant_id: str
    source: str
    insights: List[MerchantInsightItem]

    model_config = ConfigDict(from_attributes=True)
