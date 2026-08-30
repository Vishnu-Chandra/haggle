import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Numeric, String
from sqlalchemy.sql import func

from app.db.database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    order_id = Column(
        String,
        ForeignKey("orders.id"),
        nullable=False
    )

    razorpay_order_id = Column(
        String,
        nullable=True
    )

    razorpay_payment_id = Column(
        String,
        nullable=True
    )

    amount = Column(
        Numeric(12, 2),
        nullable=False
    )

    status = Column(
        String,
        nullable=False,
        default="CREATED"
    )

    created_at = Column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )