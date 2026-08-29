import uuid

from sqlalchemy import Column, DateTime, ForeignKey, JSON, String
from sqlalchemy.sql import func

from app.db.database import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    negotiation_id = Column(
        String,
        ForeignKey("negotiations.id"),
        nullable=True
    )

    order_id = Column(
        String,
        nullable=True
    )

    event_type = Column(
        String,
        nullable=False
    )

    actor = Column(
        String,
        nullable=False
    )

    payload = Column(
        JSON,
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )