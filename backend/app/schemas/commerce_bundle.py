from decimal import Decimal
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict


class CommerceBundleProduct(BaseModel):
    id: str
    name: str
    merchant_id: str
    merchant_name: str
    price: Decimal
    quantity: int = 1

    model_config = ConfigDict(from_attributes=True)


class CommerceBundleResponse(BaseModel):
    id: str
    commerce_id: Optional[str] = None
    name: str
    bundle_type: str
    products: List[CommerceBundleProduct]
    original_price: Decimal
    bundle_price: Decimal
    savings: Decimal
    discount_percent: Decimal
    active: bool
    available: bool = True
    availability_message: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommerceBundleCreateRequest(BaseModel):
    name: str
    product_ids: List[str]
    discount_percent: Optional[Decimal] = None


class BundleCheckoutRequest(BaseModel):
    bundle_id: str
    quantity: int = 1
    # Untrusted client fields that backend ignores
    bundle_price: Optional[Decimal] = None
    total_amount: Optional[Decimal] = None
    merchant_allocations: Optional[Dict[str, Any]] = None


class BundleOrderItemDetail(BaseModel):
    product_id: str
    product_name: str
    merchant_id: str
    merchant_name: str
    quantity: int
    unit_price: Decimal
    allocated_amount: Decimal

    model_config = ConfigDict(from_attributes=True)


class BundleCheckoutResponse(BaseModel):
    order_id: str
    bundle_id: str
    bundle_name: str
    quantity: int
    total_amount: Decimal
    status: str
    payment_status: str
    items: List[BundleOrderItemDetail]

    model_config = ConfigDict(from_attributes=True)


class CommerceBundleAnalyticsResponse(BaseModel):
    total_bundle_revenue: Decimal
    bundle_orders: int
    bundle_units: int
    total_bundle_savings: Decimal
    active_bundles: int
    top_bundle: Optional[Dict[str, Any]] = None
    participating_merchants: int

    model_config = ConfigDict(from_attributes=True)
