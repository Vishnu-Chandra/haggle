from pydantic import BaseModel


class BuyerDecision(BaseModel):

    decision: str

    reason: str