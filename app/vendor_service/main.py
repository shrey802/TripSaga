from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.vendor_service.config import settings
from app.vendor_service.services.database import get_db
from app.vendor_service.routers.reservations import router as reservation_router

app = FastAPI(
    title=settings.service_name,
    description="Vendor service for the distributed booking system",
    version="1.0.0"
)

app.include_router(reservation_router)

@app.get("/")
def root():
    return {
        "service": settings.service_name,
        "vendor": settings.VENDOR_NAME,
        "message": "Vendor service is running"
    }


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "vendor": settings.VENDOR_NAME,
        "database": "connected"
    }

# Depends() DI to supply resource automatically for the logic