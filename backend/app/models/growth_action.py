import uuid
from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.sql import func
from app.db.database import Base


class GrowthAction(Base):
    __tablename__ = "growth_actions"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=True,
        index=True
    )

    commerce_id = Column(
        String,
        ForeignKey("commerces.id"),
        nullable=True,
        index=True
    )

    type = Column(
        String,
        nullable=False,
        index=True
    )  # BUNDLE_RECOMMENDATION | MARGIN_OPTIMIZATION | RESTOCK_RECOMMENDATION | NEGOTIATION_OPTIMIZATION | PRODUCT_GROWTH_RECOMMENDATION

    priority = Column(
        String,
        nullable=False,
        default="MEDIUM",
        index=True
    )  # HIGH | MEDIUM | LOW

    title = Column(
        String,
        nullable=False
    )

    summary = Column(
        Text,
        nullable=True
    )

    reason = Column(
        Text,
        nullable=True
    )

    status = Column(
        String,
        nullable=False,
        default="NEW",
        index=True
    )  # NEW | REVIEWED | ACCEPTED | DISMISSED | COMPLETED

    product_ids = Column(
        JSON,
        nullable=False,
        default=list
    )

    metrics = Column(
        JSON,
        nullable=False,
        default=dict
    )

    recommendation = Column(
        JSON,
        nullable=False,
        default=dict
    )

    estimated_impact = Column(
        JSON,
        nullable=True,
        default=dict
    )

    ai_explanation = Column(
        JSON,
        nullable=True,
        default=dict
    )

    dedup_key = Column(
        String,
        nullable=False,
        index=True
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
