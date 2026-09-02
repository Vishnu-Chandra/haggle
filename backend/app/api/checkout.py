from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.commerce_bundle import (
    BundleCheckoutRequest,
    BundleCheckoutResponse
)
from app.services.commerce_bundle_service import checkout_bundle

router = APIRouter(
    prefix="/api/v1/checkout",
    tags=["checkout"]
)


@router.post("/bundles", response_model=BundleCheckoutResponse)
def checkout_bundle_endpoint(
    request: BundleCheckoutRequest,
    db: Session = Depends(get_db)
):
    """
    Customer bundle checkout endpoint. Revalidates inventory and policy, computes authoritative prices,
    atomically reserves stock, allocates revenue, and creates an order.
    """
    return checkout_bundle(
        db=db,
        bundle_id=request.bundle_id,
        quantity=request.quantity
    )
