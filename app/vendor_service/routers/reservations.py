
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.vendor_service.schemas.reservation import (
    ReleaseRequest,
    ReserveRequest,
    ReservationResponse,
    ConfirmRequest,
    
)
from app.vendor_service.services.database import get_db
from app.vendor_service.services.reservation import (
    reserve_inventory,
    InventoryUnavailable,
    confirm_reservation,
    ConfirmationFailed,
    ReservationNotFound,
    release_reservation,
    ReleaseFailed,
    InventoryNotFound
)

router = APIRouter(tags=["Reservations"])


# RESERVE ROUTES

@router.post(
    "/reserve",
    response_model=ReservationResponse,
)
def reserve(
    request: ReserveRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    try:
        result, created = reserve_inventory(
            db=db,
            saga_id=request.saga_id,
            sku=request.sku,
        )

        response.status_code = (
            status.HTTP_201_CREATED
            if created
            else status.HTTP_200_OK
        )

        return result

    except InventoryUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    except InventoryNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


# CONFIRMATION ROUTES


@router.post(
    "/confirm",
    response_model=ReservationResponse,
)

def confirm(
    request: ConfirmRequest,
    db: Session = Depends(get_db),
):
    try:
        result = confirm_reservation(
            db=db,
            saga_id=request.saga_id,
            sku=request.sku,
        )

        return result
    except ReservationNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    
    except ConfirmationFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )


# Release


@router.post("/release", response_model=ReservationResponse)
def release(
    request: ReleaseRequest,
    db: Session = Depends(get_db),
):
    try:
        result = release_reservation(
            db=db,
            saga_id=request.saga_id,
            sku=request.sku,
        )
        return result

    except ReservationNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    except ReleaseFailed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )