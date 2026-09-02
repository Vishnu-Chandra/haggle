from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class OrderCreate(BaseModel):
    product_id: str | None = None
    negotiation_id: str | None = None
    quantity: int = 1


class OrderResponse(BaseModel):
    id: str
    negotiation_id: str | None = None
    merchant_id: str
    product_id: str
    quantity: int
    unit_price: Decimal
    total_amount: Decimal
    status: str
    payment_status: str

    model_config = ConfigDict(from_attributes=True)