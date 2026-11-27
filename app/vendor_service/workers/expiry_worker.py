import asyncio
import logging

from app.database import SessionLocal
from app.vendor_service.services.reservation import expire_reservations

logger = logging.getLogger(__name__)

EXPIRY_INTERVAL = 30


def run_expiry_cycle() -> int:
    with SessionLocal() as db:
        return expire_reservations(db)


async def expiry_worker():
    logger.info("Reservation expiry worker started")

    while True:
        try:
            expired_count = await asyncio.to_thread(run_expiry_cycle)

            if expired_count > 0:
                logger.info("Expired %s reservations", expired_count)

        except Exception:
            logger.exception("Error occurred during reservation expiry cycle")

        await asyncio.sleep(EXPIRY_INTERVAL)