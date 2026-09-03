from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class OrderCreate(BaseModel):
    product_id: str | None = None
    negotiation_id: str | None = None
    quantity: int = 1
    customer_id: str | None = None


class OrderResponse(BaseModel):
    id: str
    negotiation_id: str | None = None
    merchant_id: str | None = None
    product_id: str | None = None
    customer_id: str | None = None
    order_type: str | None = None
    bundle_id: str | None = None
    quantity: int = 1
    unit_price: Decimal | None = None
    total_amount: Decimal
    status: str
    payment_status: str

    model_config = ConfigDict(from_attributes=True)