from decimal import Decimal
from pydantic import BaseModel, Field


class PolicyCreate(BaseModel):
    merchant_id: str
    max_discount_percent: Decimal = Field(default=Decimal("7.0"), ge=0, le=100)
    min_margin_percent: Decimal = Field(default=Decimal("18.0"), ge=0, le=100)
    max_order_value: Decimal = Field(default=Decimal("20000"), gt=0)
    negotiation_enabled: bool = True
    bundle_enabled: bool = True


class PolicyResponse(BaseModel):
    id: str
    merchant_id: str
    max_discount_percent: Decimal
    min_margin_percent: Decimal
    max_order_value: Decimal
    negotiation_enabled: bool
    bundle_enabled: bool

    model_config = {
        "from_attributes": True
    }
