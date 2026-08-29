import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Numeric, String
from sqlalchemy.sql import func

from app.db.database import Base


class Offer(Base):
    __tablename__ = "offers"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    negotiation_id = Column(
        String,
        ForeignKey("negotiations.id"),
        nullable=False
    )

    original_price = Column(
        Numeric(12, 2),
        nullable=False
    )

    buyer_price = Column(
        Numeric(12, 2),
        nullable=False
    )

    offered_price = Column(
        Numeric(12, 2),
        nullable=False
    )

    discount_percent = Column(
        Numeric(5, 2)
    )

    margin_percent = Column(
        Numeric(5, 2)
    )

    status = Column(
        String,
        nullable=False
    )

    reason = Column(
        String
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
