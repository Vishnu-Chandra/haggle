import uuid
from sqlalchemy import Column, String, Numeric, Boolean, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Bundle(Base):
    __tablename__ = "bundles"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    commerce_id = Column(
        String,
        ForeignKey("commerces.id"),
        nullable=True
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=True
    )

    name = Column(
        String,
        nullable=False
    )

    bundle_type = Column(
        String,
        default="SAME_MERCHANT",
        nullable=False
    )

    active = Column(
        Boolean,
        default=True,
        nullable=False
    )

    bundle_price = Column(
        Numeric(12, 2),
        nullable=False
    )

    original_price = Column(
        Numeric(12, 2),
        nullable=False
    )

    discount_percent = Column(
        Numeric(5, 2),
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    items = relationship(
        "BundleItem",
        back_populates="bundle",
        cascade="all, delete-orphan",
        lazy="joined"
    )

    commerce = relationship(
        "Commerce",
        back_populates="bundles"
    )


class BundleItem(Base):
    __tablename__ = "bundle_items"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    bundle_id = Column(
        String,
        ForeignKey("bundles.id"),
        nullable=False
    )

    product_id = Column(
        String,
        ForeignKey("products.id"),
        nullable=False
    )

    quantity = Column(
        Integer,
        nullable=False,
        default=1
    )

    bundle = relationship(
        "Bundle",
        back_populates="items"
    )

    product = relationship(
        "Product",
        lazy="joined"
    )
