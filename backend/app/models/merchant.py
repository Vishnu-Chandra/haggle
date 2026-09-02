import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Merchant(Base):
    __tablename__ = "merchants"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    commerce_id = Column(
        String,
        ForeignKey("commerces.id"),
        nullable=True,
    )
    name = Column(String, nullable=False)
    currency = Column(
        String(3),
        nullable=False,
        default="INR",
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    commerce = relationship(
        "Commerce",
        back_populates="merchants"
    )
