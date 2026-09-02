from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.commerce_bundle import CommerceBundleResponse
from app.services.commerce_bundle_service import get_customer_bundle

router = APIRouter(
    prefix="/api/v1/bundles",
    tags=["bundles"]
)


@router.get("/{bundle_id}", response_model=CommerceBundleResponse)
def get_bundle_by_id(bundle_id: str, db: Session = Depends(get_db)):
    """
    Customer-facing active bundle detail endpoint with real-time inventory availability check.
    """
    return get_customer_bundle(db=db, bundle_id=bundle_id)
