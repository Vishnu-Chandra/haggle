from pydantic import BaseModel, Field


class MerchantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    currency: str = Field(default="INR", min_length=3, max_length=3)


class MerchantResponse(BaseModel):
    id: str
    name: str
    currency: str

    model_config = {
        "from_attributes": True
    }
