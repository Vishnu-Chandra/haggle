from decimal import Decimal
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict


class BundleProductItem(BaseModel):
    id: str
    name: str
    price: Decimal
    quantity: int = 1

    model_config = ConfigDict(from_attributes=True)


class BundleCreateRequest(BaseModel):
    name: str
    product_ids: List[str]
    bundle_price: Optional[Decimal] = None  # Ignored for authoritative calculation


class BundleUpdateRequest(BaseModel):
    active: Optional[bool] = None
    name: Optional[str] = None


class BundleResponse(BaseModel):
    bundle_id: str
    merchant_id: str
    name: str
    products: List[BundleProductItem]
    original_price: Decimal
    bundle_price: Decimal
    savings: Decimal
    discount_percent: Decimal
    active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MerchantActionItem(BaseModel):
    id: str
    action_type: str
    title: str
    description: str
    created_at: datetime
    payload: Dict[str, Any]

    model_config = ConfigDict(from_attributes=True)
