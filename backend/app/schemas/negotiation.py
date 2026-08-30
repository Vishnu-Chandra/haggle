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
    buyer_price: Decimal
    counter_price: Decimal | None = None
    discount_percent: Decimal | None = None
    margin_percent: Decimal | None = None
    reason: str
    message: str | None = None
    checks: list = []
    violations: list = []

