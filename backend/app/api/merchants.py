from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.merchant import Merchant
from app.schemas.merchant import MerchantCreate, MerchantResponse

router = APIRouter(
    prefix="/api/v1/merchants",
    tags=["merchants"]
)

@router.get("/")
def list_merchants(db: Session = Depends(get_db)):
    return db.query(Merchant).all()

@router.post("/", response_model=MerchantResponse)
def create_merchant(
    merchant_data: MerchantCreate,
    db: Session = Depends(get_db)
):
    merchant = Merchant(
        name=merchant_data.name,
        currency=merchant_data.currency.upper()
    )

    db.add(merchant)
    db.commit()
    db.refresh(merchant)

    return merchant