from decimal import Decimal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session

from app.db.database import get_db

from app.models.negotiation import Negotiation
from app.models.offer import Offer
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.order import Order

from app.schemas.order import (
    OrderCreate,
    OrderResponse
)


router = APIRouter(
    prefix="/api/v1/orders",
    tags=["orders"]
)


@router.post(
    "/",
    response_model=OrderResponse
)
def create_order(
    request: OrderCreate,
    db: Session = Depends(get_db)
):

    # ================================================
    # 1. Find negotiation
    # ================================================

    negotiation = (
        db.query(Negotiation)
        .filter(
            Negotiation.id == request.negotiation_id
        )
        .first()
    )

    if not negotiation:
        raise HTTPException(
            status_code=404,
            detail="Negotiation not found"
        )

    # ================================================
    # 2. Negotiation MUST be accepted
    # ================================================

    if negotiation.status != "ACCEPTED":

        raise HTTPException(
            status_code=409,
            detail=(
                "Order can only be created "
                "from an accepted negotiation"
            )
        )

    # ================================================
    # 3. Find product
    # ================================================

    product = (
        db.query(Product)
        .filter(
            Product.id == negotiation.product_id,
            Product.active == True
        )
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    # ================================================
    # 4. Validate quantity
    # ================================================

    if request.quantity <= 0:

        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero"
        )

    # ================================================
    # 5. Find inventory
    # ================================================

    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.product_id == product.id
        )
        .first()
    )

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    available_quantity = (
        inventory.quantity
        - inventory.reserved_quantity
    )

    if request.quantity > available_quantity:

        raise HTTPException(
            status_code=409,
            detail={
                "message": "Insufficient inventory",
                "available_quantity": available_quantity
            }
        )

    # ================================================
    # 6. Get final accepted offer
    # ================================================

    accepted_offer = (
        db.query(Offer)
        .filter(
            Offer.negotiation_id
            == negotiation.id,
            Offer.status == "ACCEPTED"
        )
        .order_by(
            Offer.created_at.desc()
        )
        .first()
    )

    if not accepted_offer:

        raise HTTPException(
            status_code=409,
            detail="No accepted offer found"
        )

    # ================================================
    # 7. Use AGREED price
    # ================================================

    unit_price = Decimal(
        accepted_offer.offered_price
    )

    total_amount = (
        unit_price
        * request.quantity
    )

    # ================================================
    # 8. Reserve inventory
    # ================================================

    inventory.reserved_quantity += (
        request.quantity
    )

    # ================================================
    # 9. Create order
    # ================================================

    order = Order(

        negotiation_id=negotiation.id,

        merchant_id=negotiation.merchant_id,

        product_id=product.id,

        quantity=request.quantity,

        unit_price=unit_price,

        total_amount=total_amount,

        status="PENDING_PAYMENT",

        payment_status="PENDING"
    )

    db.add(order)

    db.commit()

    db.refresh(order)

    return order