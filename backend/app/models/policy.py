import uuid
from sqlalchemy import Column, String, Numeric, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class MerchantPolicy(Base):
    __tablename__ = "merchant_policies"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=False,
        unique=True,
    )
    max_discount_percent = Column(Numeric(5, 2), nullable=False, default=7.0)
    min_margin_percent = Column(Numeric(5, 2), nullable=False, default=18.0)
    max_order_value = Column(Numeric(12, 2), nullable=False, default=20000)
    negotiation_enabled = Column(Boolean, default=True)
    bundle_enabled = Column(Boolean, default=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    merchant = relationship("Merchant")
