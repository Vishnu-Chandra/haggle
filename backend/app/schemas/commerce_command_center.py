"""
Phase: Commerce Command Center Schemas
======================================
"""

from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict


class CommerceRevenueMetrics(BaseModel):
    total_revenue: Decimal
    total_orders: int
    completed_orders: int
    pending_orders: int
    total_profit: Decimal
    average_order_value: Decimal


class CommerceInventoryMetrics(BaseModel):
    products_monitored: int
    total_units_in_stock: int
    reserved_units: int
    available_units: int
    low_stock_count: int
    out_of_stock_count: int
    overstocked_count: int


class CommerceNegotiationMetrics(BaseModel):
    total_sessions: int
    accepted_sessions: int
    completed_negotiated_orders: int
    negotiated_revenue: Decimal
    negotiated_profit: Decimal
    haggle_revenue_share: Decimal
    negotiation_to_sale_rate: Decimal
    negotiation_acceptance_rate: Decimal


class CommerceGrowthActionSummary(BaseModel):
    active: int
    high_priority: int
    bundle: int
    margin: int
    restock: int
    product_growth: int
    negotiation: int
    completed: int


class CommerceBundleSummary(BaseModel):
    active_bundles: int
    cross_merchant_bundles: int
    bundle_opportunities: int


class CommerceCommandCenterOverviewResponse(BaseModel):
    commerce_id: str
    commerce_name: str
    merchant_count: int
    product_count: int
    currency: str
    revenue: CommerceRevenueMetrics
    inventory: CommerceInventoryMetrics
    negotiation: CommerceNegotiationMetrics
    growth_actions: CommerceGrowthActionSummary
    bundles: CommerceBundleSummary

    model_config = ConfigDict(from_attributes=True)


class MerchantPerformanceItem(BaseModel):
    merchant_id: str
    merchant_name: str
    revenue: Decimal
    orders: int
    profit: Decimal
    products: int
    available_inventory: int
    negotiation_sessions: int
    growth_actions: int

    model_config = ConfigDict(from_attributes=True)


class CommerceInventoryMerchantBreakdown(BaseModel):
    merchant_id: str
    merchant_name: str
    products: int
    available_units: int
    low_stock: int
    out_of_stock: int

    model_config = ConfigDict(from_attributes=True)


class CommerceInventoryAnalyticsResponse(BaseModel):
    commerce_id: str
    products_monitored: int
    total_units_in_stock: int
    reserved_units: int
    available_units: int
    low_stock_count: int
    out_of_stock_count: int
    overstocked_count: int
    merchants: List[CommerceInventoryMerchantBreakdown]
    products: List[Dict[str, Any]] = []

    model_config = ConfigDict(from_attributes=True)


class CommerceNegotiationAnalyticsResponse(BaseModel):
    commerce_id: str
    total_sessions: int
    accepted_sessions: int
    completed_negotiated_orders: int
    negotiated_revenue: Decimal
    negotiated_profit: Decimal
    haggle_revenue_share: Decimal
    negotiation_to_sale_rate: Decimal
    negotiation_acceptance_rate: Decimal
    merchant_breakdown: List[Dict[str, Any]] = []

    model_config = ConfigDict(from_attributes=True)


class CommerceListResponseItem(BaseModel):
    id: str
    name: str
    merchant_count: int

    model_config = ConfigDict(from_attributes=True)
