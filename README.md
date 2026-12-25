# Escrow API

> Demonstration REST API for mediating payments between buyers and sellers using fictional funds.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

## Project status

This repository contains a functional FastAPI API for a demonstration MVP: registration and authentication, fictional balances, escrow creation and tracking, delivery, release or refund, disputes, and an audit log. Alembic migrations, Docker Compose configuration, and automated tests are also included.

**No real funds are moved.** Balance credits are simulated; no payment service provider (PSP) or Mobile Money operator is integrated. This project must not be used to manage real money or deployed to production without an appropriate security review and hardening.

## How it works

```mermaid
sequenceDiagram
    actor Buyer
    participant API as Escrow API
    actor Seller
    actor Admin

    Buyer->>API: Create and fund an escrow
    Note over API: Fictional amount is moved to escrow balance
    Seller->>API: Report delivery with proof
    alt Receipt confirmed
        Buyer->>API: Confirm receipt
        API-->>Seller: Credit fictional balance
    else One party opens a dispute
        Buyer->>API: Open a dispute
        Admin->>API: Decide RELEASE or REFUND
        API-->>Buyer: Refund or credit the seller
    end
```

Amounts are integers in the minor currency unit (`amount_minor`). Supported currencies are `USD` and `CDF`.

## Roles and lifecycle

- **BUYER**: creates and funds an escrow, confirms receipt, cancels it before funding, or opens a dispute.
- **SELLER**: views their transactions, reports delivery, and may open a dispute.
- **ADMIN**: views transactions and audit logs, then resolves disputes with `RELEASE` or `REFUND`. Public registration cannot create an administrator account.

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> CANCELLED: buyer cancels
    CREATED --> FUNDED: fictional funding
    FUNDED --> DELIVERED: seller delivers
    DELIVERED --> RELEASED: buyer confirms receipt
    FUNDED --> DISPUTED: buyer or seller opens dispute
    DELIVERED --> DISPUTED: buyer or seller opens dispute
    DISPUTED --> RELEASED: admin decides RELEASE
    DISPUTED --> REFUNDED: admin decides REFUND
```

Unexpected transitions are rejected. A dispute blocks settlement until an administrator makes a decision. Mutations require an `Idempotency-Key`: the same key and request replay the initial response; reusing the key with a different request returns a `409` error.

## API

Interactive documentation is available at `/docs`, and the OpenAPI schema is available at `/openapi.json` while the service is running. Except for registration, login, and `/health`, routes require a Bearer token obtained from `/auth/token`.

| Method | Route | Description |
| --- | --- | --- |
| `GET` | `/health` | Checks the API and database connection. |
| `POST` | `/auth/register` | Registers a buyer or seller and creates USD/CDF balances. |
| `POST` | `/auth/token` | Authenticates the user and returns an access token. |
| `GET` | `/users/me` | Returns the authenticated user's profile. |
| `GET` | `/balances` | Lists available and escrowed balances. |
| `POST` | `/balances/demo-credit` | Adds a fictional credit (disabled in `production`). |
| `POST` | `/transactions` | Creates an escrow. |
| `GET` | `/transactions` | Lists accessible escrows with `limit`/`offset` pagination. |
| `GET` | `/transactions/{id}` | Returns an accessible escrow. |
| `GET` | `/transactions/{id}/logs` | Returns the escrow audit log. |
| `POST` | `/transactions/{id}/fund` | Locks the amount against the buyer's balance. |
| `POST` | `/transactions/{id}/deliver` | Records delivery and its reference/proof. |
| `POST` | `/transactions/{id}/release` | Releases funds to the seller after delivery. |
| `POST` | `/transactions/{id}/dispute` | Opens a dispute with a reason. |
| `POST` | `/transactions/{id}/resolve` | Allows an administrator to decide `RELEASE` or `REFUND` with a reason. |
| `POST` | `/transactions/{id}/cancel` | Cancels an escrow before it is funded. |

All state mutations, including fictional credits, require the `Idempotency-Key` header. Routes enforce role and transaction access controls; amounts are validated as strictly positive integers.

## Getting started with Docker Compose

Prerequisites: Docker with the Compose plugin.

```bash
cp .env.example .env
```

For local use, `.env.example` provides development values. Replace them with your own values and never reuse these credentials outside a local environment.

```bash
docker compose up --build
```

Compose starts PostgreSQL 16 and the API. The container applies Alembic migrations before starting Uvicorn. The API is available at `http://localhost:8000`, with documentation at `http://localhost:8000/docs`.

## Tests

With [uv](https://docs.astral.sh/uv/) installed, API workflow and security tests run by default against an isolated SQLite database:

```bash
uv sync --group dev
uv run pytest -q
```

The suite also includes a concurrency test that requires PostgreSQL. To run the suite in the PostgreSQL test environment defined by Compose:

```bash
docker compose --profile test up --build --abort-on-container-exit --exit-code-from integration-tests
```

## Configuration

The application reads the following environment variables (or values from `.env`):

| Variable | Purpose |
| --- | --- |
| `ENVIRONMENT` | `development`, `test`, or `production` (default: `development`). |
| `DATABASE_URL` | SQLAlchemy URL; SQLite is used by default for local development, while Compose configures PostgreSQL. |
| `JWT_SECRET_KEY` | Required startup secret with at least 32 characters. Use a private random value. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token validity period (default: 30 minutes). |
| `POSTGRES_DB` | PostgreSQL database name for Compose (default: `escrow_db`). |
| `POSTGRES_USER` | PostgreSQL user for Compose (default: `escrow`). |
| `POSTGRES_PASSWORD` | PostgreSQL password for Compose; must be set in `.env`. |
| `POSTGRES_PORT` | PostgreSQL host port for Compose (default: `5432`). |

In production, the application refuses SQLite and disables fictional credits. This restriction alone does not guarantee production readiness.

## Stack and architecture

- Python 3.12+, FastAPI, Pydantic, and SQLAlchemy 2.
- PostgreSQL 16 for Compose; SQLite for local tests.
- Alembic for migrations; pytest and httpx for tests.
- Multi-stage Docker setup for the API and tests.

```text
app/
├── core/       # Configuration, database, auth, dependencies, idempotency
├── models/     # Users, balances, transactions, audit, and idempotency
├── routers/    # Auth, users, balances, and transactions
├── schemas/    # API input and output validation
└── main.py
migrations/     # Alembic configuration and versions
tests/          # Fixtures, escrow workflows, and security checks
```

Transaction updates, audit writes, and idempotency records are performed in the same database transaction. Row locking protects concurrent balance changes on PostgreSQL. Passwords are hashed, and access tokens are signed with HS256.

## Limitations

This MVP does not include a PSP/Mobile Money integration, web or mobile interface, or dynamic support for additional currencies. Funds and credits are fictional. The `ADMIN` role requires an administrative database operation and is not exposed by public registration.

## Contributing

Contributions are welcome. For a significant change, open an issue first, then submit a pull request describing the behavior change and tests run.

## License

No license is declared in the repository at this time.
