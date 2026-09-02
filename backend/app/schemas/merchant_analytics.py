from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class MerchantOverviewResponse(BaseModel):
    merchant_id: str
    total_revenue: Decimal
    total_orders: int
    completed_orders: int
    pending_orders: int
    failed_orders: int
    total_profit: Decimal
    average_order_value: Decimal

    # Negotiation metrics
    total_negotiations: int
    accepted_negotiations: int
    countered_negotiations: int
    rejected_negotiations: int
    cancelled_negotiations: int
    negotiation_acceptance_rate: Decimal

    # Discount metrics
    average_discount_percent: Decimal
    average_negotiated_price: Decimal
    negotiated_revenue: Decimal

    model_config = ConfigDict(from_attributes=True)


class ProductPerformanceItem(BaseModel):
    product_id: str
    product_name: str
    listed_price: Decimal
    cost_price: Decimal
    units_sold: int
    revenue: Decimal
    profit: Decimal
    order_count: int

    model_config = ConfigDict(from_attributes=True)


class RecentOrderItem(BaseModel):
    order_id: str
    product_id: str
    product_name: str
    quantity: int
    unit_price: Decimal
    total_amount: Decimal
    order_status: str
    payment_status: str
    created_at: str | None = None

    model_config = ConfigDict(from_attributes=True)


class NegotiationFunnelMetrics(BaseModel):
    total: int
    countered: int
    accepted: int
    rejected: int
    cancelled: int
    completed_orders: int
    acceptance_rate: Decimal
    negotiation_to_order_rate: Decimal
    accepted_to_order_rate: Decimal

    model_config = ConfigDict(from_attributes=True)


class NegotiationRevenueMetrics(BaseModel):
    negotiated_revenue: Decimal
    negotiated_profit: Decimal
    negotiated_orders: int
    negotiated_units_sold: int
    haggle_revenue_share: Decimal
    haggle_order_share: Decimal

    model_config = ConfigDict(from_attributes=True)


class NegotiationDiscountMetrics(BaseModel):
    average_discount_percent: Decimal
    minimum_discount_percent: Decimal
    maximum_discount_percent: Decimal
    total_discount_amount: Decimal

    model_config = ConfigDict(from_attributes=True)


class NegotiationComparisonMetrics(BaseModel):
    normal_orders: int
    normal_revenue: Decimal
    normal_profit: Decimal
    negotiated_orders: int
    negotiated_revenue: Decimal
    negotiated_profit: Decimal

    model_config = ConfigDict(from_attributes=True)


class NegotiationOffersMetrics(BaseModel):
    accepted_offers: int
    rejected_offers: int
    countered_offers: int
    average_buyer_offer: Decimal
    average_accepted_price: Decimal
    average_counter_price: Decimal

    model_config = ConfigDict(from_attributes=True)


class ProductNegotiationAnalyticsItem(BaseModel):
    product_id: str
    product_name: str
    negotiations: int
    accepted_negotiations: int
    rejected_negotiations: int
    acceptance_rate: Decimal
    negotiated_orders: int
    negotiated_revenue: Decimal
    negotiated_profit: Decimal
    average_discount_percent: Decimal
    average_accepted_price: Decimal
    insight_label: str

    model_config = ConfigDict(from_attributes=True)


class NegotiationAnalyticsResponse(BaseModel):
    merchant_id: str
    funnel: NegotiationFunnelMetrics
    revenue: NegotiationRevenueMetrics
    discounts: NegotiationDiscountMetrics
    comparison: NegotiationComparisonMetrics
    offers: NegotiationOffersMetrics
    products: list[ProductNegotiationAnalyticsItem]

    model_config = ConfigDict(from_attributes=True)
