import uuid
from sqlalchemy import (
    Column,
    String,
    Integer,
    Numeric,
    DateTime,
    ForeignKey
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    order_type = Column(
        String,
        nullable=False,
        default="NORMAL"
    )

    customer_id = Column(
        String,
        nullable=True,
        index=True
    )

    bundle_id = Column(
        String,
        ForeignKey("bundles.id"),
        nullable=True
    )

    negotiation_id = Column(
        String,
        ForeignKey("negotiations.id"),
        nullable=True
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=True
    )

    product_id = Column(
        String,
        ForeignKey("products.id"),
        nullable=True
    )

    quantity = Column(
        Integer,
        nullable=False,
        default=1
    )

    unit_price = Column(
        Numeric(12, 2),
        nullable=True
    )

    total_amount = Column(
        Numeric(12, 2),
        nullable=False
    )

    status = Column(
        String,
        nullable=False,
        default="PENDING_PAYMENT"
    )

    payment_status = Column(
        String,
        nullable=False,
        default="PENDING"
    )

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    items = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="joined"
    )

    merchant = relationship("Merchant")
    product = relationship("Product")