from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db

from app.models.merchant import Merchant
from app.models.product import Product
from app.models.inventory import Inventory

from app.schemas.product import (
    ProductCreate,
    ProductResponse
)


router = APIRouter(
    prefix="/api/v1/products",
    tags=["products"]
)


# ============================================================
# GET ALL PRODUCTS
# ============================================================

@router.get(
    "/",
    response_model=list[ProductResponse]
)
def list_products(
    merchant_id: str | None = None,
    db: Session = Depends(get_db)
):
    query = (
        db.query(Product)
        .filter(Product.active == True)
    )

    if merchant_id:
        query = query.filter(
            Product.merchant_id == merchant_id
        )

    return query.all()


# ============================================================
# GET SINGLE PRODUCT
# ============================================================

@router.get(
    "/{product_id}",
    response_model=ProductResponse
)
def get_product(
    product_id: str,
    db: Session = Depends(get_db)
):
    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.active == True
        )
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    return product


# ============================================================
# CREATE PRODUCT
# ============================================================

@router.post(
    "/",
    response_model=ProductResponse
)
def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db)
):
    # --------------------------------------------------------
    # Check merchant
    # --------------------------------------------------------

    merchant = (
        db.query(Merchant)
        .filter(
            Merchant.id == product_data.merchant_id
        )
        .first()
    )

    if not merchant:
        raise HTTPException(
            status_code=404,
            detail="Merchant not found"
        )

    # --------------------------------------------------------
    # Create product
    # --------------------------------------------------------

    product = Product(
        merchant_id=product_data.merchant_id,
        name=product_data.name,
        description=product_data.description,
        category=product_data.category,
        brand=product_data.brand,
        price=product_data.price,
        cost_price=product_data.cost_price,
    )

    db.add(product)

    # Generate product.id before creating inventory
    db.flush()

    # --------------------------------------------------------
    # Create inventory
    # --------------------------------------------------------

    inventory = Inventory(
        product_id=product.id,
        quantity=product_data.quantity,
        reserved_quantity=0
    )

    db.add(inventory)

    # --------------------------------------------------------
    # Commit
    # --------------------------------------------------------

    db.commit()

    db.refresh(product)

    return product


# ============================================================
# GET PRODUCT RECOMMENDATIONS (CONTEXTUAL)
# ============================================================

@router.get(
    "/{product_id}/recommendations"
)
def get_product_recommendations(
    product_id: str,
    limit: int = 5,
    db: Session = Depends(get_db)
):
    from app.services.customer_recommendation_engine import get_product_context_recommendations
    return get_product_context_recommendations(
        db=db,
        product_id=product_id,
        limit=limit
    )