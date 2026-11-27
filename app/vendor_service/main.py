import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.vendor_service.config import settings
from app.vendor_service.services.database import get_db
from app.vendor_service.routers.reservations import router as reservation_router
from app.vendor_service.workers.expiry_worker import expiry_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    worker_task = asyncio.create_task(expiry_worker())

    yield

    # Shutdown
    worker_task.cancel()

    with suppress(asyncio.CancelledError):
        await worker_task


app = FastAPI(
    title=settings.service_name,
    description="Vendor service for the distributed booking system",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(reservation_router)


@app.get("/")
def root():
    return {
        "service": settings.service_name,
        "vendor": settings.VENDOR_NAME,
        "message": "Vendor service is running",
    }


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "vendor": settings.VENDOR_NAME,
        "database": "connected",
    }