# Schemas and Models of DB for reservation table of vendor


from datetime import datetime

from sqlalchemy import (
    String,
    Integer,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class VendorReservation(Base):
    __tablename__ = "vendor_reservations"

    __table_args__ = (
        UniqueConstraint(
            "vendor_name",
            "saga_id",
            "sku",
            name="uq_vendor_reservation_saga_sku"
        ),
        CheckConstraint(
            "status IN ('RESERVED', 'CONFIRMED', 'RELEASED', 'EXPIRED')",
            name="ck_vendor_reservation_status"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    inventory_id: Mapped[int] = mapped_column(
        ForeignKey("vendor_inventory.id"),
        nullable=False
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

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    inventory = relationship(
        "VendorInventory",
        back_populates="reservations"
    )
