
from datetime import datetime

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    CheckConstraint,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class VendorInventory(Base):
    __tablename__ = "vendor_inventory"

    __table_args__ = (
        UniqueConstraint(
            "vendor_name",
            "sku",
            name="uq_vendor_inventory_vendor_sku"
        ),
        CheckConstraint(
            "status IN ('AVAILABLE', 'RESERVED', 'CONFIRMED')",
            name="ck_vendor_inventory_status"
        ),
        Index(
            "ix_vendor_inventory_vendor_status",
            "vendor_name",
            "status"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    vendor_name: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    description: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="AVAILABLE",
        server_default="AVAILABLE"
    )

    reserved_by_saga: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    reservations = relationship(
        "VendorReservation",
        back_populates="inventory"
    )
