import asyncio
import logging

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {
    408,
    429,
    500,
    502,
    503,
    504,
}


async def retry_request(
    operation,
    max_attempts=4,
    base_delay=0.5,
):
    for attempt in range(1, max_attempts + 1):

        try:
            response = await operation()

            if response.status_code not in RETRYABLE_STATUS_CODES:
                return response

            if attempt == max_attempts:
                return response

            delay = base_delay * (2 ** (attempt - 1))

            logger.warning(
                "Request failed with status %s. "
                "Retrying attempt %s/%s in %.2f seconds",
                response.status_code,
                attempt + 1,
                max_attempts,
                delay,
            )

            await asyncio.sleep(delay)

        except (httpx.TimeoutException, httpx.TransportError):

            if attempt == max_attempts:
                raise

            delay = base_delay * (2 ** (attempt - 1))

            logger.warning(
                "Request failed due to network error. "
                "Retrying attempt %s/%s in %.2f seconds",
                attempt + 1,
                max_attempts,
                delay,
            )

            await asyncio.sleep(delay)