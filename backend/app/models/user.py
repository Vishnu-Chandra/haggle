import uuid
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    email = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    hashed_password = Column(
        String,
        nullable=False
    )

    commerce_id = Column(
        String,
        ForeignKey("commerces.id"),
        nullable=True,
        index=True
    )

    merchant_id = Column(
        String,
        ForeignKey("merchants.id"),
        nullable=True,
        index=True
    )

    role = Column(
        String,
        nullable=False,
        default="CUSTOMER"
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True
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

    commerce = relationship("Commerce")
    merchant = relationship("Merchant")
