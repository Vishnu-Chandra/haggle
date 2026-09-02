from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class InventoryStockMetrics(BaseModel):
    total: int
    reserved: int
    available: int
    status: str

    model_config = ConfigDict(from_attributes=True)


class InventorySalesMetrics(BaseModel):
    units_sold: int
    orders: int
    units_per_day: Decimal
    units_per_week: Decimal

    model_config = ConfigDict(from_attributes=True)


class InventoryStockCoverMetrics(BaseModel):
    days: Decimal | None = None
    weeks: Decimal | None = None

    model_config = ConfigDict(from_attributes=True)


class InventoryNegotiationMetrics(BaseModel):
    negotiations: int
    accepted: int
    acceptance_rate: Decimal

    model_config = ConfigDict(from_attributes=True)


class ProductInventoryReportItem(BaseModel):
    product_id: str
    product_name: str
    listed_price: Decimal
    cost_price: Decimal
    stock: InventoryStockMetrics
    sales: InventorySalesMetrics
    stock_cover: InventoryStockCoverMetrics
    negotiation: InventoryNegotiationMetrics
    restock_priority: str
    demand_inventory_status: str

    model_config = ConfigDict(from_attributes=True)


class InventorySummaryMetrics(BaseModel):
    total_products: int
    total_units: int
    reserved_units: int
    available_units: int
    low_stock_products: int
    out_of_stock_products: int
    overstocked_products: int

    model_config = ConfigDict(from_attributes=True)


class MerchantInventoryAnalyticsResponse(BaseModel):
    merchant_id: str
    analysis_period_days: int
    summary: InventorySummaryMetrics
    products: list[ProductInventoryReportItem]

    model_config = ConfigDict(from_attributes=True)
