from decimal import Decimal

from pydantic import BaseModel


class OrderCreate(BaseModel):

    negotiation_id: str

    quantity: int = 1


class OrderResponse(BaseModel):

    id: str

    negotiation_id: str

    merchant_id: str

    product_id: str

    quantity: int

    unit_price: Decimal

    total_amount: Decimal

    status: str

    payment_status: str

    class Config:
        from_attributes = True