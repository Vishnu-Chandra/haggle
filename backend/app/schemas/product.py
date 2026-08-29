from decimal import Decimal
from pydantic import BaseModel, Field


class ProductCreate(BaseModel):
    merchant_id: str
    name: str
    description: str | None = None
    category: str | None = None
    brand: str | None = None
    price: Decimal = Field(gt=0)
    cost_price: Decimal = Field(gt=0)
    quantity: int = Field(default=0, ge=0)


class ProductResponse(BaseModel):
    id: str
    merchant_id: str
    name: str
    description: str | None = None
    category: str | None = None
    brand: str | None = None
    price: Decimal
    active: bool

    model_config = {
        "from_attributes": True
    }
