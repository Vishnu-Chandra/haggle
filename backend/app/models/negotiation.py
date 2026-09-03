import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Negotiation(Base):
    __tablename__ = "negotiations"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False
    )

    product_id = Column(
        String,
        ForeignKey("products.id"),
        nullable=False
    )

    buyer_session_id = Column(
        String,
        nullable=False
    )

    customer_id = Column(
        String,
        nullable=True,
        index=True
    )

    status = Column(
        String,
        nullable=False,
        default="ACTIVE"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    merchant = relationship("Merchant")
    product = relationship("Product")