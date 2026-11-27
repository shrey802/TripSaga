from sqlalchemy import insert, update, func, select, text
from sqlalchemy.orm import Session

from fastapi import APIRouter, Depends, HTTPException, status

from app.vendor_service.config import settings
from app.vendor_service.models.inventory import VendorInventory
from app.vendor_service.models.reservation import VendorReservation
from app.vendor_service.models.audit_log import VendorAuditLog

class InventoryUnavailable(Exception):
    """Raised when the requested inventory cannot be reserved."""

class ReservationNotFound(Exception):
    pass

class ConfirmationFailed(Exception):
    pass

class ReservationFailed(Exception):
    pass

class ReleaseFailed(Exception):
    pass

class InventoryNotFound(Exception):
    pass



# RESERVATION FEATURE

def reserve_inventory(
    db: Session,
    saga_id: str,
    sku: str,
) -> tuple[dict, bool]:
    
    vendor_name = settings.VENDOR_NAME.lower()

    # begin() creates new session
    with db.begin():

    # 1st Idempotency check.
    # Has this Saga already attempted this logical reservation if yes return the data from reservation

        existing_stmt = (
            select(VendorReservation, VendorInventory.expires_at)
            .join(
                VendorInventory,
                VendorReservation.inventory_id == VendorInventory.id
            )
            .where(
                VendorReservation.vendor_name == vendor_name,
                VendorReservation.saga_id == saga_id,
                VendorReservation.sku == sku,
            )
        )
        existing = db.execute(existing_stmt).one_or_none()
        if existing:
            reservation, expires_at = existing

            # if already exists return the data itself
            return {
                "vendor_name": vendor_name,
                "saga_id": saga_id,
                "sku": sku,
                "status": reservation.status,
                "expires_at": expires_at,
            },False
        
        reserve_stmt = (
            update(VendorInventory)
            .where(
                VendorInventory.vendor_name == vendor_name,
                VendorInventory.sku == sku,
                VendorInventory.status == "AVAILABLE",
            )
            .values(
                status="RESERVED",
                reserved_by_saga=saga_id,
                expires_at=func.now() + text("INTERVAL '10 minutes'"),
            )
            .returning(
                VendorInventory.id,
                VendorInventory.expires_at,
            )
        )

        inventory_result = db.execute(reserve_stmt).one_or_none()

        if inventory_result is None:
            existing = db.execute(existing_stmt).one_or_none()
            if existing:
                reservation, expires_at = existing

                return {
                    "vendor_name": vendor_name,
                    "saga_id": saga_id,
                    "sku": sku,
                    "status": reservation.status,
                    "expires_at": expires_at,
                }, False

            # 2. Check whether inventory actually exists
            inventory_check = db.execute(
                select(VendorInventory.status).where(
                    VendorInventory.vendor_name == vendor_name,
                    VendorInventory.sku == sku,
                )
            ).scalar_one_or_none()

            # 3. SKU doesn't exist
            if inventory_check is None:
                raise InventoryNotFound(
                    f"Inventory SKU {sku} does not exist "
                    f"for vendor {vendor_name}"
                )


            raise InventoryUnavailable(
                f"Inventory {sku} is unavailable for vendor {vendor_name}"
            )

        inventory_id, expires_at = inventory_result

        reservation = VendorReservation(
            inventory_id=inventory_id,
            vendor_name=vendor_name,
            saga_id=saga_id,
            sku=sku,
            status="RESERVED"
        )

        db.add(reservation)

        audit = VendorAuditLog(
            vendor_name=vendor_name,
            saga_id=saga_id,
            sku=sku,
            operation="RESERVE",
            result="SUCCESS",
            details={
                "message": "Inventory successfully reserved",
                "reservation_status": "RESERVED",
            },
        )

        db.add(audit)

        db.flush()

        return {
            "vendor_name": vendor_name,
            "saga_id": saga_id,
            "sku": sku,
            "status": "RESERVED",
            "expires_at": expires_at,
        }, True
    


# EXPIRY FEATURE


def expire_reservations(db: Session) -> int:

    vendor_name = settings.VENDOR_NAME.lower()

    with db.begin():

        # 1. Find reservations whose hold has expired
        expired_inventory_stmt = (
            select(VendorInventory)
            .where(
                VendorInventory.vendor_name == vendor_name,
                VendorInventory.status == "RESERVED",
                VendorInventory.expires_at <= func.now(),
            )
            .with_for_update(skip_locked=True)
        )

        expired_inventory = db.execute(
            expired_inventory_stmt
        ).scalars().all()

        expired_count = 0

        # 2. Process each expired inventory item
        for inventory in expired_inventory:

            saga_id = inventory.reserved_by_saga
            sku = inventory.sku

            # Find the reservation associated with this inventory
            reservation_stmt = (
                select(VendorReservation)
                .where(
                    VendorReservation.inventory_id == inventory.id,
                    VendorReservation.vendor_name == vendor_name,
                    VendorReservation.saga_id == saga_id,
                    VendorReservation.sku == sku,
                    VendorReservation.status == "RESERVED",
                )
            )

            reservation = db.execute(
                reservation_stmt
            ).scalar_one_or_none()

            # Safety check: reservation must exist
            if reservation is None:
                raise RuntimeError(
                    f"Reservation record missing for "
                    f"inventory {inventory.id}, Saga {saga_id}, SKU {sku}"
                )

            # 3. Inventory → AVAILABLE
            inventory.status = "AVAILABLE"
            inventory.reserved_by_saga = None
            inventory.expires_at = None

            # 4. Reservation → EXPIRED
            reservation.status = "EXPIRED"

            # 5. Audit log
            audit = VendorAuditLog(
                vendor_name=vendor_name,
                saga_id=saga_id,
                sku=sku,
                operation="EXPIRE",
                result="SUCCESS",
                details={
                    "message": "Reservation expired automatically",
                },
            )

            db.add(audit)

            expired_count += 1

        db.flush()

        return expired_count


# CONFIRMATION FEATURE

def confirm_reservation(
        db: Session,
        saga_id: str,
        sku:str
) -> dict:
    vendor_name = settings.VENDOR_NAME.lower()

    with db.begin():

        # find existing reservation exists

        existing_stmt = (
            select (
                VendorReservation,
                VendorInventory.expires_at,
            ).join(
                VendorInventory,
                VendorReservation.inventory_id == VendorInventory.id,
            ).where(
                VendorReservation.vendor_name == vendor_name,
                VendorReservation.saga_id == saga_id,
                VendorReservation.sku == sku,
            )
        )

        existing = db.execute(existing_stmt).one_or_none()

        if existing is None:
            raise ReservationNotFound(
                f"No reservation found for Saga {saga_id}"
            )

        # if reservation exists then we extract expiry time and reservation info
        reservation, expires_at = existing

        
        if reservation.status == "CONFIRMED":
            return {
                "vendor_name": vendor_name,
                "saga_id": saga_id,
                "sku": sku,
                "status": "CONFIRMED",
            }
        

        if reservation.status != "RESERVED":
            raise ConfirmationFailed(
                f"Cannot confirm reservation in status. Try Again Later"
                f"{reservation.status}"
            )
        

        inventory_stmt = (
            update(VendorInventory)
            .where(
                VendorInventory.id == reservation.inventory_id,
                VendorInventory.vendor_name == vendor_name,
                VendorInventory.status == "RESERVED",
                VendorInventory.reserved_by_saga == saga_id,
                VendorInventory.expires_at > func.now(),
            )
            .values(
                status="CONFIRMED",
                expires_at=None,
            )
            .returning(VendorInventory.id)
        )

        inventory_result = db.execute(
            inventory_stmt
        ).one_or_none()

        # Failure of inventory result
        if inventory_result is None:
            
            latest_status = db.execute(
                select(
                VendorReservation.status).where(
                VendorReservation.vendor_name == vendor_name,
                VendorReservation.saga_id == saga_id,
                VendorReservation.sku == sku,
            )
            ).scalar_one_or_none()

            if latest_status == 'CONFIRMED':
                return {
                    "vendor_name": vendor_name,
                    "saga_id": saga_id,
                    "sku": sku,
                    "status": "CONFIRMED",
                }

            raise ConfirmationFailed(
                "Reservation expired or inventory state changed"
            )

        reservation.status = "CONFIRMED"

        # Create audit log
        audit = VendorAuditLog(
            vendor_name=vendor_name,
            saga_id=saga_id,
            sku=sku,
            operation="CONFIRM",
            result="SUCCESS",
            details={
                "message": "Reservation successfully confirmed",
            },
        )

        db.add(audit)

        # Send pending SQL statements to database
        db.flush()

        # Return successful response
        return {
            "vendor_name": vendor_name,
            "saga_id": saga_id,
            "sku": sku,
            "status": "CONFIRMED",
            "expires_at": None,
        }



# RELEASE FEATURE


def release_reservation(
        db: Session,
        saga_id: str,
        sku: str
) -> dict:
    vendor_name = settings.VENDOR_NAME.lower()

    with db.begin():

        reservation_stmt = (
            select(VendorReservation)
            .where(
                VendorReservation.vendor_name == vendor_name,
                VendorReservation.saga_id == saga_id,
                VendorReservation.sku == sku,
            ).with_for_update()
        )

        reservation = db.execute(
            reservation_stmt
        ).scalar_one_or_none()

        if reservation is None:
            raise ReservationNotFound(
                f"No reservation found for Saga {saga_id}, SKU {sku}"
            )
        
        if reservation.status == "RELEASED":
            return {
                "vendor_name": vendor_name,
                "saga_id": saga_id,
                "sku": sku,
                "status": "RELEASED",
                "expires_at": None,
            }
        
        if reservation.status == "CONFIRMED":
            raise ReleaseFailed(
                "Cannot release a confirmed reservation"
            )
        
        if reservation.status == "EXPIRED":
            return {
                "vendor_name": vendor_name,
                "saga_id": saga_id,
                "sku": sku,
                "status": "EXPIRED",
                "expires_at": None,
            }
        
        if reservation.status != "RESERVED":
            raise ReleaseFailed(
                f"Cannot release reservation in status "
                f"{reservation.status}"
            )


        inventory_stmt = (
            update(VendorInventory)
            .where(
                VendorInventory.id == reservation.inventory_id,
                VendorInventory.vendor_name == vendor_name,
                VendorInventory.status == "RESERVED",
                VendorInventory.reserved_by_saga == saga_id,
            )
            .values(
                status="AVAILABLE",
                reserved_by_saga=None,
                expires_at=None,
            )
            .returning(VendorInventory.id)
        )

        inventory_result = db.execute(
            inventory_stmt
        ).one_or_none()

        if inventory_result is None:
            raise ReleaseFailed(
                "Inventory state changed or reservation ownership mismatch"
            )

        reservation.status = "RELEASED"

        # 10. Create audit log
        audit = VendorAuditLog(
            vendor_name=vendor_name,
            saga_id=saga_id,
            sku=sku,
            operation="RELEASE",
            result="SUCCESS",
            details={
                "message": "Reservation successfully released"
            },
        )

        db.add(audit)

        # Ensure SQL changes are executed before leaving transaction
        db.flush()

        # 11. Return result
        return {
            "vendor_name": vendor_name,
            "saga_id": saga_id,
            "sku": sku,
            "status": "RELEASED",
            "expires_at": None,
        }
