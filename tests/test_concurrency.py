import asyncio
import httpx


BASE_URL = "http://127.0.0.1:8001"
SKU = "CONCURRENCY-001"


async def reserve(client, saga_id):
    return await client.post(
        f"{BASE_URL}/reserve",
        json={
            "saga_id": saga_id,
            "sku": SKU,
        },
    )


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:

        requests = [
            reserve(client, f"saga-concurrency-{i}")
            for i in range(1, 6)
        ]

        responses = await asyncio.gather(*requests)

        successful = []
        failed = []

        for i, response in enumerate(responses, start=1):
            print(f"\nRequest {i}")
            print("Status:", response.status_code)
            print("Response:", response.json())

            if response.status_code == 201:
                successful.append(response)

            elif response.status_code == 409:
                failed.append(response)

        print("\n========== SUMMARY ==========")
        print("Total requests:", len(responses))
        print("Successful reservations:", len(successful))
        print("Conflicts:", len(failed))

        assert len(successful) == 1, (
            f"Expected 1 success, got {len(successful)}"
        )

        assert len(failed) == 4, (
            f"Expected 4 conflicts, got {len(failed)}"
        )

        print("\nCONCURRENCY TEST PASSED!")


if __name__ == "__main__":
    asyncio.run(main())