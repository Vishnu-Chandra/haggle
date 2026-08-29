from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.merchant import Merchant
from app.models.policy import MerchantPolicy
from app.schemas.policy import PolicyCreate, PolicyResponse

router = APIRouter(
    prefix="/api/v1/policies",
    tags=["policies"]
)


@router.get("/", response_model=list[PolicyResponse])
def list_policies(db: Session = Depends(get_db)):
    return db.query(MerchantPolicy).all()


@router.post("/", response_model=PolicyResponse)
def create_policy(
    policy_data: PolicyCreate,
    db: Session = Depends(get_db)
):
    merchant = db.query(Merchant).filter(Merchant.id == policy_data.merchant_id).first()
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")

    existing = db.query(MerchantPolicy).filter(MerchantPolicy.merchant_id == policy_data.merchant_id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Policy already exists for merchant")

    policy = MerchantPolicy(
        merchant_id=policy_data.merchant_id,
        max_discount_percent=policy_data.max_discount_percent,
        min_margin_percent=policy_data.min_margin_percent,
        max_order_value=policy_data.max_order_value,
        negotiation_enabled=policy_data.negotiation_enabled,
        bundle_enabled=policy_data.bundle_enabled
    )

    db.add(policy)
    db.commit()
    db.refresh(policy)

    return policy
