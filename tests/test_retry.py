import asyncio

import httpx

from app.orchestrator.services.retry import retry_request


def test_retry_succeeds_after_two_failures():

    async def test():
        attempts = 0

        async def fake_operation():
            nonlocal attempts
            attempts += 1

            if attempts <= 2:
                return httpx.Response(503)

            return httpx.Response(200, json={"status": "success"})

        response = await retry_request(
            operation=fake_operation,
            max_attempts=4,
            base_delay=0,
        )

        assert response.status_code == 200
        assert attempts == 3

    asyncio.run(test())


def test_non_retryable_status_is_not_retried():

    async def test():
        attempts = 0

        async def fake_operation():
            nonlocal attempts
            attempts += 1

            return httpx.Response(409)

        response = await retry_request(
            operation=fake_operation,
            max_attempts=4,
            base_delay=0,
        )

        assert response.status_code == 409
        assert attempts == 1

    asyncio.run(test())


def test_retry_exhausted():

    async def test():
        attempts = 0

        async def fake_operation():
            nonlocal attempts
            attempts += 1

            return httpx.Response(503)

        response = await retry_request(
            operation=fake_operation,
            max_attempts=4,
            base_delay=0,
        )

        assert response.status_code == 503
        assert attempts == 4

    asyncio.run(test())


def test_retry_after_connection_error():

    async def test():
        attempts = 0

        async def fake_operation():
            nonlocal attempts
            attempts += 1

            if attempts == 1:
                raise httpx.ConnectError("Connection failed")

            return httpx.Response(200)

        response = await retry_request(
            operation=fake_operation,
            max_attempts=4,
            base_delay=0,
        )

        assert response.status_code == 200
        assert attempts == 2

    asyncio.run(test())