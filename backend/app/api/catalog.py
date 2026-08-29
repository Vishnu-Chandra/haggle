from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.product import Product
from app.models.inventory import Inventory


router = APIRouter(
    prefix="/api/v1/catalog",
    tags=["catalog"]
)


@router.get("/search")
def search_catalog(
    q: str | None = None,
    max_price: float | None = None,
    category: str | None = None,
    db: Session = Depends(get_db)
):

    query = (
        db.query(Product)
        .filter(Product.active == True)
    )

    if q:
        search = f"%{q}%"

        query = query.filter(
            Product.name.ilike(search)
            | Product.description.ilike(search)
            | Product.brand.ilike(search)
        )

    if max_price:
        query = query.filter(
            Product.price <= max_price
        )

    if category:
        query = query.filter(
            Product.category.ilike(category)
        )

    products = query.all()

    results = []

    for product in products:

        inventory = (
            db.query(Inventory)
            .filter(
                Inventory.product_id == product.id
            )
            .first()
        )

        available = 0

        if inventory:
            available = (
                inventory.quantity
                - inventory.reserved_quantity
            )

        results.append({
            "product_id": product.id,
            "name": product.name,
            "description": product.description,
            "category": product.category,
            "brand": product.brand,
            "price": str(product.price),
            "available_quantity": available
        })

    return {
        "results": results
    }
