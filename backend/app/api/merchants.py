from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.merchant import Merchant
from app.schemas.merchant import MerchantCreate, MerchantResponse


router = APIRouter(
    prefix="/api/v1/merchants",
    tags=["merchants"]
)


# ---------------------------------------------------------
# GET ALL MERCHANTS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[MerchantResponse]
)
def list_merchants(
    db: Session = Depends(get_db)
):
    """
    Get all merchants.
    """
    merchants = (
        db.query(Merchant)
        .order_by(Merchant.created_at.desc())
        .all()
    )

    return merchants


# ---------------------------------------------------------
# GET SINGLE MERCHANT
# ---------------------------------------------------------

@router.get(
    "/{merchant_id}",
    response_model=MerchantResponse
)
def get_merchant(
    merchant_id: str,
    db: Session = Depends(get_db)
):
    """
    Get a merchant by ID.
    """

    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )

    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    return merchant


# ---------------------------------------------------------
# CREATE MERCHANT
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=MerchantResponse,
    status_code=201
)
def create_merchant(
    merchant_data: MerchantCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new merchant.
    """

    # Check whether email already exists
    existing_merchant = (
        db.query(Merchant)
        .filter(
            Merchant.email == merchant_data.email
        )
        .first()
    )

    if existing_merchant:
        raise HTTPException(
            status_code=409,
            detail="Merchant with this email already exists"
        )

    merchant = Merchant(
        name=merchant_data.name,
        email=merchant_data.email,
        currency=merchant_data.currency.upper()
    )

    db.add(merchant)
    db.commit()
    db.refresh(merchant)

    return merchant