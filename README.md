# TripSaga --- Distributed Booking System

> A backend engineering project demonstrating vendor-based booking
> services, reliable reservation lifecycles, database transactions,
> idempotency, concurrency safety, expiration, retries, and the Saga
> pattern. The Vendor Services are implemented; the Orchestrator and
> end-to-end Saga workflow are planned next.

## Table of Contents

-   [Overview](#overview)
-   [Project Goals](#project-goals)
-   [Architecture](#architecture)
-   [Vendor Services](#vendor-services)
-   [Technology Stack](#technology-stack)
-   [Repository Structure](#repository-structure)
-   [Database Design](#database-design)
-   [Database Migrations with
    Alembic](#database-migrations-with-alembic)
-   [Reservation Lifecycle](#reservation-lifecycle)
-   [API Endpoints](#api-endpoints)
-   [Engineering Concepts and Design
    Decisions](#engineering-concepts-and-design-decisions)
-   [Reliability Features](#reliability-features)
-   [Expiry Worker](#expiry-worker)
-   [Retry Policy](#retry-policy)
-   [Concurrency Protection](#concurrency-protection)
-   [Testing](#testing)
-   [Running the Vendor Services](#running-the-vendor-services)
-   [Seed Inventory](#seed-inventory)
-   [Example API Requests](#example-api-requests)
-   [Configuration](#configuration)
-   [Current Status and Roadmap](#current-status-and-roadmap)

------------------------------------------------------------------------

## Overview

TripSaga is a distributed booking system designed around independently
running vendor services. A customer booking can involve multiple
vendors---for example, a flight, hotel, and concert ticket. Each vendor
exposes a consistent reservation API and manages its own inventory and
reservation lifecycle.

The project is being developed incrementally:

1.  Build a reliable, reusable Vendor Service.
2.  Run separate Flight, Hotel, and Concert vendor instances.
3.  Build an Orchestrator that coordinates multi-vendor bookings.
4.  Implement Saga state persistence, compensation, and recovery.
5.  Add end-to-end integration tests and containerized deployment.

The current implementation focuses on the Vendor Service lifecycle and
its reliability guarantees. The Orchestrator is not yet implemented.

## Project Goals

-   Build REST APIs with clear service boundaries.
-   Model inventory and reservation state in PostgreSQL.
-   Prevent double booking and inventory overselling.
-   Safely handle duplicate requests and retries.
-   Make reservations expire automatically if they are abandoned.
-   Record operations in an audit trail.
-   Practice transaction boundaries and concurrency control.
-   Use database migrations to manage schema changes.
-   Build a foundation for a multi-service Saga workflow.

## Architecture

### Vendor instances

The same Vendor Service codebase is configured and run as separate
instances:

  Vendor    Environment identity      Local port
  --------- ----------------------- ------------
  Flight    `VENDOR_NAME=flight`          `8001`
  Hotel     `VENDOR_NAME=hotel`           `8002`
  Concert   `VENDOR_NAME=concert`         `8003`

Each instance exposes the same endpoints and uses its vendor identity to
scope database operations.

**Current development architecture:** all vendor instances use the same
Neon PostgreSQL database and shared tables. Data is logically isolated
using `vendor_name`. This simplifies local development and demonstrates
service-level behavior. In a production microservice architecture, each
service would generally own its database.

``` mermaid
flowchart TD
    Client[Customer / API Client]
    Client --> Flight[Flight Vendor :8001]
    Client --> Hotel[Hotel Vendor :8002]
    Client --> Concert[Concert Vendor :8003]

    Flight --> DB[(Neon PostgreSQL)]
    Hotel --> DB
    Concert --> DB

    Flight --> FW[Flight expiry worker]
    Hotel --> HW[Hotel expiry worker]
    Concert --> CW[Concert expiry worker]
```

Each running instance starts its own expiry worker through FastAPI's
application lifespan.

## Vendor Services

All vendor instances use the same implementation. The vendor name is
supplied through the `VENDOR_NAME` environment variable.

A vendor manages:

-   Inventory items that customers can book.
-   Reservations associated with a Saga ID.
-   Reservation states and expiration.
-   Confirmation and release operations.
-   Audit records for operations.
-   Safe handling of duplicate requests.

The service is vendor-generic: a SKU represents the vendor's bookable
item. The service does not need flight-, hotel-, or concert-specific
business logic for the core reservation lifecycle.

## Technology Stack

  -----------------------------------------------------------------------
  Technology                          Purpose
  ----------------------------------- -----------------------------------
  Python 3.12                         Application language

  FastAPI                             REST API framework and request
                                      handling

  Pydantic                            Request/response validation and
                                      schemas

  SQLAlchemy                          ORM, database queries, and
                                      transaction management

  PostgreSQL                          Persistent relational data store

  Neon                                Hosted PostgreSQL development
                                      database

  Alembic                             Versioned database schema
                                      migrations

  Uvicorn                             ASGI server

  HTTPX                               HTTP client and async request
                                      testing

  Pytest                              Automated tests

  asyncio                             Asynchronous execution for workers
                                      and concurrent HTTP tests

  Git / GitHub                        Version control and project
                                      collaboration
  -----------------------------------------------------------------------

## Repository Structure

The structure below represents the Vendor Service and the Orchestrator
foundation. Some Orchestrator modules are placeholders for the next
development phase.

``` text
TripSaga/
├── app/
│   ├── __init__.py
│   ├── database.py
│   │
│   ├── vendor_service/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── config.py
│   │   │
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── inventory.py
│   │   │   ├── reservation.py
│   │   │   └── audit_log.py
│   │   │
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── reservation.py
│   │   │
│   │   ├── routers/
│   │   │   ├── __init__.py
│   │   │   └── reservations.py
│   │   │
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── reservation.py
│   │   │
│   │   └── workers/
│   │       ├── __init__.py
│   │       └── expiry_worker.py
│   │
│   └── orchestrator/
│       ├── __init__.py
│       └── services/
│           └── retry.py
│
├── alembic/
│   ├── versions/
│   └── env.py
│
├── tests/
│   ├── test_retry.py
│   └── test_concurrency_http.py
│
├── alembic.ini
├── requirements.txt
├── .env                 # Local secrets; do not commit
├── .gitignore
└── .venv/               # Local virtual environment; do not commit
```

### Request flow through the application

For a reservation request:

``` text
HTTP request
    |
    v
vendor_service/main.py
    |  FastAPI app, lifespan, router registration
    v
routers/reservations.py
    |  Endpoint and HTTP status handling
    v
schemas/reservation.py
    |  Request validation / response schema
    v
services/reservation.py
    |  Reservation business logic and transaction
    v
SQLAlchemy models + app/database.py
    |
    v
Neon PostgreSQL
    |-- vendor_inventory
    |-- vendor_reservations
    └── vendor_audit_logs
```

The router handles HTTP concerns. The service layer handles business
logic. Models define database structure. The database module centralizes
engine and session configuration.

## Database Design

The Vendor Service uses three primary tables.

### 1. `vendor_inventory`

**Purpose:** What items can customers book, and what is their current
availability?

  -----------------------------------------------------------------------
  Field                               Purpose
  ----------------------------------- -----------------------------------
  `id`                                Internal primary key

  `sku`                               Business identifier for the
                                      bookable item

  `vendor_name`                       Identifies which vendor owns the
                                      inventory

  `description`                       Human-readable inventory
                                      description

  `status`                            Current inventory state

  `reserved_by_saga`                  Saga currently holding the
                                      inventory, if reserved

  `expires_at`                        Reservation hold expiry timestamp

  `created_at`                        Record creation timestamp
  -----------------------------------------------------------------------

Inventory states used by the lifecycle:

-   `AVAILABLE`
-   `RESERVED`
-   `CONFIRMED`

The database has a vendor/SKU uniqueness rule so a vendor cannot
accidentally have duplicate inventory records for the same SKU.
Different vendors may use the same SKU value because `vendor_name` is
part of the identity.

### 2. `vendor_reservations`

**Purpose:** Which Saga reserved an item, and what happened to that
reservation?

  Field            Purpose
  ---------------- ----------------------------------------------
  `id`             Internal primary key
  `inventory_id`   Foreign key referencing inventory
  `sku`            Business SKU associated with the reservation
  `vendor_name`    Vendor identity
  `saga_id`        Identifier of the booking workflow
  `status`         Reservation lifecycle state
  `created_at`     Creation timestamp
  `updated_at`     Last update timestamp

Reservation states:

-   `RESERVED`
-   `CONFIRMED`
-   `RELEASED`
-   `EXPIRED`

A uniqueness constraint on `(vendor_name, saga_id, sku)` prevents
duplicate reservation records for the same logical reservation.

### 3. `vendor_audit_logs`

**Purpose:** What operations did the vendor perform, and when?

  -----------------------------------------------------------------------
  Field                               Purpose
  ----------------------------------- -----------------------------------
  `id`                                Internal primary key

  `vendor_name`                       Vendor identity

  `saga_id`                           Saga associated with the operation

  `sku`                               Inventory item affected

  `operation`                         Operation performed, such as
                                      `RESERVE`, `CONFIRM`, `RELEASE`, or
                                      `EXPIRE`

  `result`                            Operation outcome

  `details`                           Additional structured information,
                                      stored as JSONB

  `created_at`                        Timestamp of the audit event
  -----------------------------------------------------------------------

Audit records provide a history of lifecycle operations and support
debugging and traceability.

## Database Migrations with Alembic

Alembic is used to version and apply database schema changes. Instead of
manually changing the schema in each environment, migrations provide a
repeatable, reviewable history of schema changes.

SQLAlchemy models define the desired schema. Alembic autogenerate
compares model metadata with the current database schema and proposes a
migration. Generated migrations must be reviewed before applying them.

### Migration workflow

``` bash
# Generate a migration from model/schema changes
alembic revision --autogenerate -m "create vendor tables"

# Apply migrations to the configured database
alembic upgrade head
```

The migration file is created under `alembic/versions/`. Applying it
updates the schema in Neon PostgreSQL.

**Why migrations?**

-   Reproducible schema changes across environments.
-   Migration history is version-controlled.
-   Teams can review schema changes.
-   Changes such as new columns, indexes, constraints, or tables can be
    safely tracked.
-   Avoid relying on undocumented manual database edits.

## Reservation Lifecycle

### Reserve

A customer or future Orchestrator requests an inventory hold.

``` http
POST /reserve
```

High-level flow:

1.  Validate the request.
2.  Scope the operation by `vendor_name`, `saga_id`, and `sku`.
3.  Check whether the same logical reservation already exists.
4.  Atomically change inventory from `AVAILABLE` to `RESERVED`.
5.  Set `reserved_by_saga` and `expires_at`.
6.  Insert a reservation row with `RESERVED`.
7.  Insert a `RESERVE` audit record.
8.  Commit all state changes together.
9.  Return the reservation result.

If the SKU does not exist for that vendor, the API returns `404`. If the
SKU exists but is not available, it returns `409`.

### Confirm

``` http
POST /confirm
```

High-level flow:

1.  Find the reservation for the vendor, Saga ID, and SKU.
2.  Validate that the reservation is eligible for confirmation.
3.  Ensure it has not expired.
4.  Transition inventory and reservation to `CONFIRMED`.
5.  Clear the expiry hold.
6.  Record a `CONFIRM` audit event.
7.  Commit the state changes together.

Confirmed reservations cannot be released through the normal release
endpoint.

### Release

``` http
POST /release
```

Release is the Vendor Service's compensation operation. It frees a
reservation that is still in `RESERVED` state.

High-level flow:

1.  Find the reservation using vendor, Saga ID, and SKU.
2.  Validate its state.
3.  If already released, return the existing successful state
    (idempotent behavior).
4.  Reject release of a confirmed reservation.
5.  Atomically return inventory to `AVAILABLE`.
6.  Clear `reserved_by_saga` and `expires_at`.
7.  Change reservation status to `RELEASED`.
8.  Write a `RELEASE` audit record.
9.  Commit all changes together.

Released inventory can be reserved again by another Saga.

### Expiry

Reservations are temporary holds. If a reservation is not confirmed
within its hold window, it expires. The current hold duration is 10
minutes.

The expiry worker detects expired holds, returns inventory to
`AVAILABLE`, changes the reservation to `EXPIRED`, clears hold metadata,
and writes an `EXPIRE` audit record.

### Lifecycle diagram

``` mermaid
flowchart TD
    A[Client / Orchestrator] --> B[POST /reserve]
    B --> C{Inventory available?}
    C -- No --> D[409 Inventory Unavailable]
    C -- Yes --> E[Atomic inventory update]
    E --> F[Create RESERVED reservation]
    F --> G[Write RESERVE audit]
    G --> H[Commit transaction]
    H --> I{Next operation}

    I -- Confirm --> J[POST /confirm]
    J --> K{Valid and not expired?}
    K -- Yes --> L[Inventory CONFIRMED]
    L --> M[Reservation CONFIRMED]
    M --> N[CONFIRM audit]
    K -- No --> O[Confirmation rejected]

    I -- Release --> P[POST /release]
    P --> Q{Reservation state}
    Q -- RESERVED --> R[Inventory AVAILABLE]
    R --> S[Reservation RELEASED]
    S --> T[RELEASE audit]
    Q -- Already RELEASED --> U[Return existing success]
    Q -- CONFIRMED --> V[Reject with 409]

    I -- Hold expires --> W[Expiry worker]
    W --> X[Inventory AVAILABLE]
    X --> Y[Reservation EXPIRED]
    Y --> Z[EXPIRE audit]
```

## API Endpoints

  Method   Endpoint     Purpose
  -------- ------------ -----------------------------------------------
  `GET`    `/`          Service identity and basic status
  `GET`    `/health`    Health check, including database connectivity
  `POST`   `/reserve`   Reserve available inventory
  `POST`   `/confirm`   Confirm an active reservation
  `POST`   `/release`   Release a reserved item

FastAPI provides interactive API documentation at `/docs` for each
running vendor instance.

## Engineering Concepts and Design Decisions

### Atomicity and database transactions

Inventory, reservation, and audit changes for a lifecycle operation
belong to one transaction.

The service uses SQLAlchemy transaction scopes, such as:

``` python
with db.begin():
    # Perform state changes
    # Insert reservation
    # Insert audit record
    # Commit together when the scope succeeds
```

If an operation raises an error before commit, the transaction rolls
back. This prevents partially applied state changes---for example,
inventory being reserved without a corresponding reservation record.

### ACID properties

PostgreSQL transactions provide the foundation for ACID behavior:

-   **Atomicity:** All changes in the transaction commit, or they roll
    back.
-   **Consistency:** Constraints and valid state transitions preserve
    data integrity.
-   **Isolation:** Concurrent transactions are handled according to
    PostgreSQL's transaction isolation and locking behavior.
-   **Durability:** Committed changes persist.

### Idempotency

Idempotency means repeating the same logical operation produces the same
effective result without duplicating side effects.

The reservation identity is scoped by vendor, Saga ID, and SKU. The same
Saga ID and SKU must be used when retrying the same logical reservation.

Duplicate reserve, confirm, and release requests are handled safely.
Existing state is returned where the operation has already succeeded,
rather than creating duplicate reservations or repeating state changes
unnecessarily.

Idempotency is particularly important when a client times out after the
server commits but before the response reaches the client.

### Concurrency safety and race conditions

A race condition can occur when multiple requests try to reserve the
same item nearly simultaneously.

**Do not use an unprotected `SELECT AVAILABLE` followed by a separate
`UPDATE`.** Both requests could read `AVAILABLE` before either changes
it.

Instead, the service uses an atomic conditional update:

``` sql
UPDATE vendor_inventory
SET status = 'RESERVED',
    reserved_by_saga = :saga_id,
    expires_at = NOW() + INTERVAL '10 minutes'
WHERE vendor_name = :vendor_name
  AND sku = :sku
  AND status = 'AVAILABLE'
RETURNING id, expires_at;
```

Only a request that successfully changes the row from `AVAILABLE` can
proceed to create the reservation. PostgreSQL coordinates concurrent
updates to the same row and re-evaluates the condition as needed.

This prevents two different Sagas from successfully acquiring the same
inventory item.

### Ownership and vendor isolation

All inventory and reservation operations are scoped by vendor identity.
A reservation must match the relevant vendor, Saga ID, and SKU.

Because the three development instances share a database, `vendor_name`
is essential for preventing one vendor instance from acting on another
vendor's records.

### Auditability

Successful lifecycle operations create audit records in the same
transaction as the corresponding state changes.

This avoids committing an inventory change while leaving its associated
successful audit entry missing.

### Reusability

Released or expired inventory returns to `AVAILABLE`, allowing a new
Saga to reserve it.

## Reliability Features

### Inventory unavailable handling

-   Unknown SKU for a vendor: `404 Not Found`.
-   Existing but unavailable SKU: `409 Conflict`.
-   Existing idempotent reservation: return the existing reservation
    result.

These distinguish missing resources from business conflicts.

### Idempotent operations

Repeated Reserve, Confirm, and Release calls for the same logical
operation do not create duplicate reservation records or repeat
successful state transitions unnecessarily.

### Reservation expiry

A reservation hold is set to 10 minutes. Confirm validates that the
reservation is still eligible and has not expired. The worker cleans up
expired holds and frees inventory.

### Release / compensation

The release endpoint reverses an active reservation hold:

-   Inventory becomes `AVAILABLE`.
-   Reservation becomes `RELEASED`.
-   Hold metadata is cleared.
-   Audit record is created.

A confirmed reservation cannot be released through this endpoint.

### Retries

A retry utility has been created in the Orchestrator foundation. It uses
exponential backoff and retries selected transient HTTP statuses and
transport errors.

Current retry policy:

  Failure                      Retry?
  ---------------------------- --------
  Connection/transport error   Yes
  Timeout                      Yes
  HTTP `408`                   Yes
  HTTP `429`                   Yes
  HTTP `500`                   Yes
  HTTP `502`                   Yes
  HTTP `503`                   Yes
  HTTP `504`                   Yes
  HTTP `400`                   No
  HTTP `401` / `403`           No
  HTTP `404`                   No
  HTTP `409`                   No

Maximum attempts: **4 total** (one initial attempt and up to three
retries).

Configured backoff delays:

  Retry               Delay
  ----------- -------------
  1st retry     0.5 seconds
  2nd retry        1 second
  3rd retry       2 seconds

Formula:

``` text
delay = base_delay * 2 ** (attempt - 1)
```

The retry utility is not yet integrated into a real
Orchestrator-to-Vendor call. HTTP integration testing of retries is
planned for the Orchestrator phase. Retry unit tests should be run and
their results recorded before marking the retry milestone fully
verified.

Retries of a reservation must use the same Saga ID and SKU to preserve
idempotency.

### Recovery

The Vendor Service has recovery protections through database
transactions, idempotency, reservation expiry, and release.

Advanced distributed recovery is planned for the Orchestrator:

-   Persist Saga state and completed steps.
-   Detect incomplete Sagas after restart.
-   Resume or compensate unfinished operations.
-   Retry transient failures.
-   Use durable coordination rather than relying only on in-memory
    state.

## Expiry Worker

Each Vendor Service instance starts an expiry worker automatically
during FastAPI application startup through the lifespan handler.

The worker:

1.  Runs an expiry cycle immediately after startup.
2.  Checks for expired reservations every 30 seconds.
3.  Uses database time to identify expired holds.
4.  Locks eligible inventory rows so competing workers do not process
    the same row.
5.  Updates inventory, reservation, and audit state together in a
    transaction.
6.  Logs successful expirations.
7.  Catches cycle-level errors so the worker can continue running.

For an expired reservation:

  Table                   Change
  ----------------------- -------------------------------
  `vendor_inventory`      `RESERVED` → `AVAILABLE`
  `reserved_by_saga`      Cleared
  `expires_at`            Cleared
  `vendor_reservations`   `RESERVED` → `EXPIRED`
  `vendor_audit_logs`     Add `EXPIRE / SUCCESS` record

The worker is integrated into the FastAPI lifespan, so it starts with
the service and shuts down with it. It does not require a separate
manual command in the current development setup.

## Concurrency Protection

A real HTTP test sends five simultaneous requests for the same single
inventory item.

Expected result:

-   One request receives `201 Created`.
-   Four requests receive `409 Conflict`.
-   Exactly one reservation is created.
-   Inventory has exactly one Saga owner.

This validates the atomic conditional update against concurrent HTTP
requests rather than sequential requests.

## Testing

Tests are run against the actual Flight Vendor API for HTTP lifecycle
and concurrency behavior. Retry logic is also being tested separately
with unit tests.

### Lifecycle / API test coverage

  -----------------------------------------------------------------------
  Scenario                            Expected behavior
  ----------------------------------- -----------------------------------
  Reserve available SKU               `201`, reservation `RESERVED`

  Duplicate reserve, same Saga/SKU    Existing reservation returned; no
                                      duplicate

  Different Saga requests already     `409`
  reserved SKU                        

  Reserve unknown SKU                 `404`

  Confirm reserved item               `200`, reservation `CONFIRMED`

  Duplicate confirm                   Existing confirmed state returned

  Release reserved item               `200`, reservation `RELEASED`,
                                      inventory available

  Duplicate release                   Existing released state returned

  Release confirmed item              `409`

  Unknown Saga confirm                `404`

  Unknown Saga release                `404`

  Rebook released inventory with new  New reservation succeeds
  Saga                                

  Expiry worker processes expired     Inventory freed; reservation
  hold                                `EXPIRED`; audit recorded

  Confirm expired reservation         Rejected

  Five simultaneous requests for one  Exactly one success, four conflicts
  SKU                                 
  -----------------------------------------------------------------------

### Release-specific checks

-   Normal release frees inventory.
-   Duplicate release does not duplicate state changes.
-   Confirmed reservation cannot be released.
-   Wrong Saga ID cannot release another Saga's inventory.
-   Unknown reservation returns `404`.
-   Successful release is audit logged.
-   Inventory can be booked again after release.
-   Inventory, reservation, and audit changes commit together.

### Concurrency test

Run the concurrency test against the vendor instance after ensuring its
test SKU is available:

``` bash
python tests/test_concurrency_http.py
```

The test launches five requests using `asyncio.gather()` and asserts one
`201` and four `409` responses.

### Retry unit tests

The retry utility test suite should cover:

-   Retryable status followed by success.
-   Non-retryable status is not retried.
-   Retry attempts exhausted.
-   Connection error followed by success.
-   Timeout followed by success.

Run:

``` bash
pytest -v tests/test_retry.py
```

### Running the test suite

``` bash
pytest -v
```

Tests using real HTTP requests require the relevant vendor instance to
be running and the test inventory to be in the expected initial state.

## Running the Vendor Services

### Prerequisites

-   Python 3.12+
-   PostgreSQL database (development uses Neon)
-   Git
-   Virtual environment

### Setup

``` bash
git clone <your-repository-url>
cd TripSaga

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file in the project root:

``` env
DATABASE_URL=your_neon_postgresql_connection_string
VENDOR_NAME=flight
```

Never commit `.env` or database credentials.

### Apply migrations

``` bash
alembic upgrade head
```

### Start Flight

``` bash
VENDOR_NAME=flight uvicorn app.vendor_service.main:app --port 8001
```

### Start Hotel

In another terminal, activate the environment and run:

``` bash
VENDOR_NAME=hotel uvicorn app.vendor_service.main:app --port 8002
```

### Start Concert

In another terminal:

``` bash
VENDOR_NAME=concert uvicorn app.vendor_service.main:app --port 8003
```

Each process starts its own expiry worker. All currently connect to the
configured shared Neon database.

### Health checks

``` bash
curl http://localhost:8001/health
curl http://localhost:8002/health
curl http://localhost:8003/health
```

Interactive Swagger docs:

-   Flight: `http://localhost:8001/docs`
-   Hotel: `http://localhost:8002/docs`
-   Concert: `http://localhost:8003/docs`

## Seed Inventory

Example SQL to seed one item per vendor:

``` sql
INSERT INTO vendor_inventory (
    vendor_name,
    sku,
    description,
    status
)
VALUES
    ('flight', 'FLIGHT-101', 'Mumbai to Delhi flight', 'AVAILABLE'),
    ('hotel', 'HOTEL-101', 'Mumbai hotel room', 'AVAILABLE'),
    ('concert', 'CONCERT-101', 'Concert ticket', 'AVAILABLE')
ON CONFLICT (vendor_name, sku) DO NOTHING;
```

Check inventory:

``` sql
SELECT vendor_name, sku, status, reserved_by_saga, expires_at
FROM vendor_inventory
ORDER BY vendor_name, sku;
```

## Example API Requests

### Reserve

``` bash
curl -X POST http://localhost:8001/reserve \
  -H "Content-Type: application/json" \
  -d '{
    "saga_id": "saga-demo-001",
    "sku": "FLIGHT-101"
  }'
```

### Confirm

``` bash
curl -X POST http://localhost:8001/confirm \
  -H "Content-Type: application/json" \
  -d '{
    "saga_id": "saga-demo-001",
    "sku": "FLIGHT-101"
  }'
```

### Release

``` bash
curl -X POST http://localhost:8001/release \
  -H "Content-Type: application/json" \
  -d '{
    "saga_id": "saga-demo-001",
    "sku": "FLIGHT-101"
  }'
```

Use a test SKU and a unique Saga ID when exercising the API. A confirmed
reservation cannot be released through the normal release operation.

## Configuration

  Setting                     Description
  --------------------------- ----------------------------------
  `DATABASE_URL`              PostgreSQL connection string
  `VENDOR_NAME`               Vendor identity for this process
  Port                        Set through the Uvicorn command
  Reservation hold duration   Currently 10 minutes
  Expiry worker interval      Currently 30 seconds
  Retry attempts              4 total attempts
  Retry base delay            0.5 seconds

The SQLAlchemy engine and session factory are centralized in
`app/database.py`. The database dependency provides sessions to API
requests and closes them after the request lifecycle.

## Current Status and Roadmap

### Implemented in Vendor Service

-   [x] FastAPI Vendor Service
-   [x] Vendor configuration through environment variable
-   [x] Reserve endpoint
-   [x] Confirm endpoint
-   [x] Release endpoint / compensation
-   [x] Inventory, reservation, and audit models
-   [x] SQLAlchemy database configuration
-   [x] Neon PostgreSQL integration
-   [x] Alembic migrations
-   [x] Inventory unavailable handling (`404` / `409`)
-   [x] Idempotent reserve, confirm, and release operations
-   [x] Transactional state changes
-   [x] Reservation expiry
-   [x] Automatic expiry worker
-   [x] Concurrency protection with atomic conditional update
-   [x] Five simultaneous request concurrency test passed for Flight
-   [x] Vendor can be configured for Flight, Hotel, or Concert using the
    same codebase

### In progress / verification

-   [ ] Complete the same API/reliability test matrix for Hotel
-   [ ] Complete the same API/reliability test matrix for Concert
-   [ ] Run and verify retry unit tests
-   [ ] Record test results in CI

### Planned

-   [ ] Vendor HTTP client in the Orchestrator
-   [ ] Integrate retry utility with real vendor HTTP calls
-   [ ] Orchestrator API
-   [ ] Saga state machine
-   [ ] Saga persistence (`saga_instances`, `saga_steps`)
-   [ ] Multi-vendor reserve/confirm coordination
-   [ ] Reverse-order compensation on failure
-   [ ] Recovery worker for interrupted Sagas
-   [ ] Transactional outbox
-   [ ] End-to-end integration tests
-   [ ] Docker Compose
-   [ ] GitHub Actions CI
-   [ ] Architecture and sequence diagrams for the complete system

------------------------------------------------------------------------

## Engineering Rules

1.  **Never** perform an unprotected availability `SELECT` followed by
    an `UPDATE`.
2.  **Never** commit inventory changes separately from the reservation
    and audit changes for the same operation.
3.  **Always** scope vendor data operations by `vendor_name`.
4.  Retry the same logical operation with the same Saga ID and SKU.
5.  Do not keep a database transaction open while making HTTP calls to
    other services. The future Orchestrator coordinates remote calls
    outside local database transactions.
6.  Validate reservation state before every lifecycle transition.
7.  Keep successful state changes and audit records transactionally
    consistent.
8.  Use database constraints as a final integrity guard, not only
    application-level checks.

## Why this project matters

TripSaga is intended to demonstrate practical backend and
distributed-systems engineering:

-   API design and request validation.
-   Relational modeling and schema migrations.
-   Transaction boundaries and atomicity.
-   Idempotency and safe retry behavior.
-   Concurrency control and prevention of overselling.
-   Background processing and time-based cleanup.
-   State machines and business invariants.
-   Auditability and failure handling.
-   Service boundaries and the foundation for Saga orchestration.

The next major milestone is the Orchestrator, which will coordinate the
three Vendor Services into a complete distributed booking workflow.
