# TripSaga — Distributed Booking System

A backend project demonstrating reliable distributed reservations using independent vendor services and the Saga pattern.

## Tech Stack

- **Python 3.12** — Application language
- **FastAPI + Uvicorn** — REST APIs and service execution
- **Pydantic** — Request/response validation
- **PostgreSQL (Neon)** — Persistent storage
- **SQLAlchemy 2.0 + Alembic** — ORM and database migrations
- **HTTPX + asyncio** — Asynchronous HTTP communication
- **Pytest** — Automated testing

## What We've Built

### 1. Vendor Services

Built one reusable FastAPI Vendor Service and deployed three independent instances:

| Vendor | Port |
|---|---:|
| Flight | 8001 |
| Hotel | 8002 |
| Concert | 8003 |

Each instance uses the same APIs, database models, reservation logic, and expiry worker. Vendor identity is configured through `VENDOR_NAME`.

### 2. Reservation Lifecycle

Implemented three core APIs:

- `POST /reserve` — Atomically reserves available inventory.
- `POST /confirm` — Confirms a reservation.
- `POST /release` — Releases an active reservation.

Also implemented:
- Idempotency using Saga ID and SKU.
- Atomic database transactions for inventory, reservations, and audit logs.
- Concurrency protection against double booking.
- Automatic reservation expiry using a background worker.
- Retry utility with exponential backoff for transient failures.

## What We've Tested

- Complete reservation lifecycle: reserve, confirm, release, and expiry.
- Duplicate requests and idempotent behavior.
- Five simultaneous requests competing for one SKU: **one success, four conflicts**.
- Concurrent booking simulation with **50 customers** competing for Flight, Hotel, and Concert.
- Partial reservation compensation and subsequent booking confirmation.
- Final PostgreSQL state verification: one complete booking across all three vendors, with partial reservations released.

The three vendor instances currently share one Neon PostgreSQL database, with records isolated by `vendor_name`.

## What's Next — Orchestrator

The next milestone is implementing the actual Booking Orchestrator.

Important planned features:

1. **Booking API** — Accept a customer booking request.
2. **Saga Coordination** — Coordinate reservations across Flight, Hotel, and Concert.
3. **Confirmation** — Confirm only after all required reservations succeed.
4. **Compensation** — Release successful reservations when another vendor fails.
5. **Idempotency** — Use stable Saga IDs to safely handle duplicate booking requests.
6. **Retry & Recovery** — Handle transient failures and recover interrupted workflows.
7. **Saga Persistence** — Store workflow status and completed steps in PostgreSQL so progress survives restarts.

### Project Goal

Build a reliable distributed booking system that demonstrates backend engineering fundamentals: REST APIs, database transactions, concurrency control, idempotency, fault handling, and distributed workflow orchestration.