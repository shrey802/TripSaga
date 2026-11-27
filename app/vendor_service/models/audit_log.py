
from datetime import datetime

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class VendorAuditLog(Base):
    __tablename__ = "vendor_audit_logs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    vendor_name: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    saga_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    operation: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    result: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    details: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
