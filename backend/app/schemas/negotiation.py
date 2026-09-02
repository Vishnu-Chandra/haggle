from decimal import Decimal
from pydantic import BaseModel, Field


class NegotiationRequest(BaseModel):
    product_id: str
    buyer_price: Decimal = Field(gt=0)
    quantity: int = Field(default=1, gt=0)
    message: str | None = None



class NegotiationResponse(BaseModel):
    negotiation_id: str
    status: str
    product_id: str
    original_price: Decimal
    original_total: Decimal | None = None
    buyer_price: Decimal
    quantity: int = 1
    unit_price: Decimal | None = None
    total_amount: Decimal | None = None
    counter_price: Decimal | None = None
    discount_percent: Decimal | None = None
    margin_percent: Decimal | None = None
    reason: str
    message: str | None = None
    checks: list = []
    violations: list = []

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    negotiation_id: str
    intent: str
    message: str
    status: str
    quantity: int | None = None
    unit_price: Decimal | None = None
    total_amount: Decimal | None = None
    original_total: Decimal | None = None
    buyer_price: Decimal | None = None
    counter_price: Decimal | None = None
    bundle_price: Decimal | None = None
    savings: Decimal | None = None
    discount_percent: Decimal | None = None
    bundle_products: list | None = None



class NegotiationStartRequest(BaseModel):
    product_id: str
    quantity: int = Field(default=1, gt=0)


class NegotiationStartResponse(BaseModel):
    negotiation_id: str
    product_id: str
    quantity: int
    status: str
    message: str
