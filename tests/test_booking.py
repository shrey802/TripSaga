
import asyncio
import httpx


# ==================================================
# CONFIGURATION
# ==================================================

CUSTOMER_COUNT = 50

VENDORS = {
    "flight": {
        "url": "http://127.0.0.1:8001",
        "sku": "SAGA-FLIGHT-001",
    },
    "hotel": {
        "url": "http://127.0.0.1:8002",
        "sku": "SAGA-HOTEL-001",
    },
    "concert": {
        "url": "http://127.0.0.1:8003",
        "sku": "SAGA-CONCERT-001",
    },
}



async def check_services(client):

    for vendor, config in VENDORS.items():

        response = await client.get(
            f"{config['url']}/health"
        )

        response.raise_for_status()

        data = response.json()

        if data.get("vendor") != vendor:
            raise RuntimeError(
                f"Wrong vendor running on {config['url']}. "
                f"Expected {vendor}, got {data.get('vendor')}"
            )

        if data.get("database") != "connected":
            raise RuntimeError(
                f"{vendor} database is not connected"
            )

        print(f"{vendor}: healthy and database connected")



async def reserve(client, vendor, saga_id):

    config = VENDORS[vendor]

    response = await client.post(
        f"{config['url']}/reserve",
        json={
            "saga_id": saga_id,
            "sku": config["sku"],
        },
    )

    if response.status_code == 409:
        print(f"[{saga_id}] {vendor}: unavailable")
        return False

    response.raise_for_status()

    print(f"[{saga_id}] {vendor}: reserved")

    return True


async def release(client, vendor, saga_id):

    config = VENDORS[vendor]

    response = await client.post(
        f"{config['url']}/release",
        json={
            "saga_id": saga_id,
            "sku": config["sku"],
        },
    )

    response.raise_for_status()

    print(f"[{saga_id}] {vendor}: released")


async def confirm(client, vendor, saga_id):

    config = VENDORS[vendor]

    response = await client.post(
        f"{config['url']}/confirm",
        json={
            "saga_id": saga_id,
            "sku": config["sku"],
        },
    )

    response.raise_for_status()

    print(f"[{saga_id}] {vendor}: confirmed")




async def compensate(client, saga_id, reserved_vendors):

    print(f"\n[{saga_id}] Starting compensation")

    # Release resources in reverse vendor order.
    for vendor in reversed(reserved_vendors):

        await release(
            client,
            vendor,
            saga_id,
        )

    print(f"[{saga_id}] Compensation completed\n")


async def confirm_all(client, saga_id):

    print(f"\n[{saga_id}] Starting confirmation")

    # Confirmation happens only after all reservations succeed.
    for vendor in VENDORS:

        await confirm(
            client,
            vendor,
            saga_id,
        )

    print(f"\n[{saga_id}] BOOKING COMPLETED")

    return "BOOKED"



async def concurrent_customer(client, customer_number):

    saga_id = (
        f"customer-{customer_number:03d}-attempt-01"
    )

    print(f"\n[{saga_id}] Starting booking attempt")

    vendors = list(VENDORS.keys())

    # Request all three resources concurrently.
    results = await asyncio.gather(
        *[
            reserve(client, vendor, saga_id)
            for vendor in vendors
        ],
        return_exceptions=True,
    )

    # Find requests that definitely succeeded.
    reserved_vendors = [
        vendor
        for vendor, result in zip(vendors, results)
        if result is True
    ]

    # Find requests whose outcomes are uncertain.
    errors = [
        result
        for result in results
        if isinstance(result, BaseException)
    ]

    if errors:

        # Release the reservations we know succeeded.
        if reserved_vendors:
            await compensate(
                client,
                saga_id,
                reserved_vendors,
            )

        # An errored request might also have reserved inventory.
        # Stop the test and inspect the database.
        raise RuntimeError(
            f"{saga_id}: HTTP request failed. "
            "A vendor outcome may be unknown. "
            "Inspect database state before continuing."
        ) from errors[0]

    # All three resources must be reserved.
    if len(reserved_vendors) == len(vendors):

        print(f"\n[{saga_id}] All resources reserved")

        return await confirm_all(
            client,
            saga_id,
        )

    # Some reservations succeeded and others failed.
    if reserved_vendors:

        await compensate(
            client,
            saga_id,
            reserved_vendors,
        )

        return "COMPENSATED"

    print(f"[{saga_id}] No resources reserved")

    return "UNAVAILABLE"




async def sequential_retry(client, customer_number):

    saga_id = (
        f"customer-{customer_number:03d}-attempt-02"
    )

    print(f"\n[{saga_id}] Starting retry")

    reserved_vendors = []

    # Reservation stage
    for vendor in VENDORS:

        try:

            success = await reserve(
                client,
                vendor,
                saga_id,
            )

        except Exception:

            # Release known successful reservations.
            if reserved_vendors:
                await compensate(
                    client,
                    saga_id,
                    reserved_vendors,
                )

            # The failed request might have committed.
            # Do not automatically retry.
            raise

        if not success:

           
            # Compensate previously reserved resources.
            if reserved_vendors:

                await compensate(
                    client,
                    saga_id,
                    reserved_vendors,
                )

            return False

        reserved_vendors.append(vendor)

    # All three reservations succeeded.
    print(f"\n[{saga_id}] All resources reserved")

   
    return await confirm_all(
        client,
        saga_id,
    )



async def main():

    timeout = httpx.Timeout(
    connect=10.0,
    read=60.0,
    write=10.0,
    pool=30.0,
    )

    async with httpx.AsyncClient(
        timeout=timeout
    ) as client:

        # Verify all services before sending booking requests.
        print("\n========== HEALTH CHECK ==========")

        await check_services(client)


        print("\n========== PHASE 1 ==========")

        print(
            f"Launching {CUSTOMER_COUNT} "
            "concurrent customers\n"
        )

        tasks = [
            concurrent_customer(
                client,
                customer_number,
            )
            for customer_number in range(
                1,
                CUSTOMER_COUNT + 1,
            )
        ]

        # Wait for every customer workflow to finish.
        results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        errors = [
            result
            for result in results
            if isinstance(result, BaseException)
        ]

        # Never start Phase 2 if a workflow failed.
        if errors:

            print("\n========== PHASE 1 ERROR ==========")

            for error in errors:
                print(error)

            raise RuntimeError(
                "A customer workflow failed. "
                "Inspect the database before retrying."
            ) from errors[0]

        booked_count = results.count("BOOKED")

        compensated_count = results.count(
            "COMPENSATED"
        )

        unavailable_count = results.count(
            "UNAVAILABLE"
        )

        print("\n========== PHASE 1 RESULTS ==========")

        print("Booked:", booked_count)
        print("Compensated:", compensated_count)
        print("Unavailable:", unavailable_count)

        if booked_count > 1:

            raise RuntimeError(
                "Unexpected result: more than one complete booking"
            )

        

        if booked_count == 1:

            print(
                "\nA customer already booked all three resources."
            )

        else:

            print("\n========== PHASE 2 ==========")

            print(
                "Trying customers again after compensation\n"
            )

            retry_succeeded = False

            for customer_number in range(
                1,
                CUSTOMER_COUNT + 1,
            ):

                result = await sequential_retry(
                    client,
                    customer_number,
                )

                if result == "BOOKED":

                    retry_succeeded = True

                    break

            if not retry_succeeded:

                raise RuntimeError(
                    "No customer could complete the booking."
                )

        print("\n========== TEST COMPLETED ==========")



if __name__ == "__main__":

    asyncio.run(main())
