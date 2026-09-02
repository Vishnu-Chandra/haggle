import uuid
from sqlalchemy import Column, String, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class Commerce(Base):
    __tablename__ = "commerces"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    name = Column(
        String,
        nullable=False,
        default="Default Commerce"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    merchants = relationship(
        "Merchant",
        back_populates="commerce"
    )

    bundles = relationship(
        "Bundle",
        back_populates="commerce"
    )
