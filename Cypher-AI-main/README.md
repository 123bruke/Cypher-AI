# Cypher-AI

Cypher-AI is a FastAPI backend for biomedical data work. This document describes the current backend: application setup, configuration, API endpoints, PostgreSQL access, and tests.

The backend uses Python 3.11, FastAPI, Pydantic Settings, and SQLAlchemy 2.0 with the asyncpg driver.

---

## Table of Contents

1. [Project Structure](#1-project-structure)
2. [Requirements](#2-requirements)
3. [Setup](#3-setup)
4. [Configuration](#4-configuration)
5. [Running the Application](#5-running-the-application)
6. [API Endpoints](#6-api-endpoints)
7. [Folder Reference](#7-folder-reference)
8. [Database Usage](#8-database-usage)
9. [Testing](#9-testing)
10. [Known Limitations](#10-known-limitations)

---

## 1. Project Structure

```text
Cypher-AI-main/
├── backend/
│   ├── __init__.py
│   ├── cypher.py                  # Copy of the original script
│   ├── api/
│   │   ├── __init__.py            # Exports the v1 and central routers
│   │   ├── router.py              # Central API router (version registration)
│   │   └── v1/
│   │       ├── __init__.py        # Re-exports the v1 router
│   │       ├── router.py          # Aggregates v1 domain routers
│   │   ├── health.py          # Database readiness and liveness endpoints
│   │       ├── routes.py          # Base v1 endpoints
│   │       ├── genes.py           # Async gene lookup and history endpoints
│   │       ├── proteins.py        # Async UniProt protein endpoint
│   │       ├── diseases.py        # Diseases domain router (placeholder)
│   │       └── pathways.py        # Pathways domain router (placeholder)
│   ├── app/
│   │   ├── __init__.py
│   │   └── main.py                # FastAPI app factory and entry point
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py              # Static constants (API prefix, defaults)
│   │   ├── dependencies.py        # Shared FastAPI dependencies
│   │   ├── exceptions.py          # Error classes and handlers
│   │   ├── lifecycle.py           # Startup and shutdown hooks
│   │   ├── logging.py             # Central logging setup
│   │   ├── requests.py            # Short import path for request helpers
│   │   ├── settings.py            # Pydantic Settings
│   │   ├── schemas/               # Pydantic schema package
│   │   │   ├── __init__.py        # Public schema imports
│   │   │   ├── base.py            # BaseSchema, BaseRequest, validate_request
│   │   │   ├── common.py          # ShortText, pagination schemas
│   │   │   ├── response.py        # Response envelopes and API response models
│   │   │   └── health.py          # Health and readiness response models
│   │   └── database/
│   │       ├── __init__.py        # Public database API
│   │       ├── base.py            # SQLAlchemy declarative Base
│   │       ├── engine.py          # Shared async engine
│   │       ├── lifecycle.py       # Database startup and shutdown manager
│   │       └── session.py         # Session factory and get_db dependency
│   └── services/
│       ├── __init__.py
│       └── system.py              # Services for the system endpoints
├── tests/
│   ├── conftest.py                # Shared fixtures and helpers
│   ├── core/                      # Unit tests for core helpers
│   ├── services/                  # Unit tests for services
│   ├── database/                  # Unit tests for database lifecycle
│   ├── health/                    # Unit tests for health endpoints
│   ├── test_app_init.py
│   ├── test_config.py
│   ├── test_database_config.py
│   ├── test_database_engine.py
│   ├── test_database_integration.py
│   ├── test_database_session.py
│   ├── test_docs_openapi.py
│   ├── test_exceptions.py
│   ├── test_health.py
│   ├── test_health_ready.py
│   ├── test_requests.py           # Request model rules and 422 errors
│   ├── test_routing.py
│   ├── test_schemas.py            # Schema rules, response models, safe 500
│   └── test_startup.py
├── cypher.py                      # Original script (unchanged)
├── .env.example                   # Environment template
├── pytest.ini                     # Pytest configuration
└── requirements.txt               # Python dependencies
```

---

## 2. Requirements

- Python 3.11 or newer
- PostgreSQL 14 or newer (for the database features)
- The packages in `requirements.txt`:

  | Package             | Version  | Purpose                              |
  |---------------------|----------|--------------------------------------|
  | `fastapi`           | 0.104.1  | Web framework                        |
  | `uvicorn[standard]` | 0.24.0   | ASGI server                          |
  | `pydantic`          | 2.5.2    | Data models                          |
  | `pydantic-settings` | 2.1.0    | Settings from environment variables  |
  | `starlette`         | 0.27.0   | ASGI toolkit                         |
  | `python-dotenv`     | 1.0.0    | `.env` file loading                  |
  | `sqlalchemy[asyncio]` | 2.0.49 | Async ORM and SQL toolkit            |
  | `asyncpg`           | 0.32.0   | Async PostgreSQL driver              |
  | `greenlet`          | 3.5.0    | Required by SQLAlchemy async mode    |
  | `pytest`            | 9.1.1    | Test runner                          |
  | `pytest-asyncio`    | 1.4.1    | Async test support                   |
  | `httpx`             | 0.24.1   | HTTP client used by the test client  |

---

## 3. Setup

### 3.1 Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

```bash
# Windows (Git Bash)
source .venv/Scripts/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate
```

### 3.2 Install dependencies

```bash
pip install -r requirements.txt
```

### 3.3 Create the environment file

```bash
cp .env.example .env
```

Open `.env` and set the database values. See [Configuration](#4-configuration).

---

## 4. Configuration

All settings load from environment variables or from the `.env` file. The settings class is `CypherAISettings` in `backend/core/settings.py`.

### 4.1 Application settings

| Variable                      | Default        | Description                                  |
|-------------------------------|----------------|----------------------------------------------|
| `APP_NAME`                    | `Cypher-AI`    | Application title                            |
| `APP_VERSION`                 | `1.0.0`        | Application version                          |
| `DEBUG`                       | `false`        | Debug mode. Also enables reload for uvicorn  |
| `API_PREFIX`                  | `/api/v1`      | API prefix                                   |
| `HOST`                        | `0.0.0.0`      | Host for `python -m backend.app.main`        |
| `PORT`                        | `8000`         | Port for `python -m backend.app.main`        |
| `CORS_ORIGINS`                | `*`            | Comma-separated list of allowed origins      |
| `LOG_LEVEL`                   | `INFO`         | Log level                                    |
| `SECRET_KEY`                  | empty          | Secret key (not used yet)                    |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30`           | Token lifetime (not used yet)                |

CORS note:

- `CORS_ORIGINS=*` allows all origins and turns off credentials.
- A comma-separated list allows only those origins and turns on credentials.

### 4.2 PostgreSQL settings

You can set the database in one of two ways.

**Option 1: full connection string**

```env
DATABASE_URL=postgresql+asyncpg://user:password@127.0.0.1:5432/cypher_ai
```

Plain `postgresql://` and `postgres://` URLs also work. The app changes them to `postgresql+asyncpg://`.

**Option 2: separate values**

```env
DATABASE_URL=
DB_HOST=127.0.0.1
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=your-password
DB_NAME=cypher_ai
```

| Variable         | Default     | Description                                   |
|------------------|-------------|-----------------------------------------------|
| `DATABASE_URL`   | empty       | Full connection string. Overrides `DB_*`      |
| `DB_HOST`        | `127.0.0.1` | Database host                                 |
| `DB_PORT`        | `5432`      | Database port                                 |
| `DB_USER`        | `postgres`  | Database user                                 |
| `DB_PASSWORD`    | empty       | Database password                             |
| `DB_NAME`        | `cypher_ai` | Database name                                 |
| `DB_POOL_SIZE`   | `5`         | Number of pooled connections                  |
| `DB_MAX_OVERFLOW`| `10`        | Extra connections above the pool size         |
| `DB_POOL_TIMEOUT`| `30`        | Seconds to wait for a free connection         |
| `DB_POOL_RECYCLE`| `1800`      | Seconds before a pooled connection is renewed |
| `DB_ECHO`        | `false`     | Log all SQL statements                        |
| `TEST_DATABASE_URL` | empty    | Isolated database for integration tests       |

The code never hardcodes database passwords. It builds the connection URL from these values at runtime.

Settings validation runs at startup and stops the app with a clear error when a value is not valid:

- `DATABASE_URL` must start with `postgresql+asyncpg://`, `postgresql://`, or `postgres://`.
- `DB_HOST`, `DB_USER`, and `DB_NAME` cannot be empty. Spaces around values are removed.
- `DB_PORT` must be 1 to 65535.
- `DB_POOL_SIZE` must be 1 or more. `DB_MAX_OVERFLOW` must be 0 or more.
- `DB_POOL_TIMEOUT` must be 1 or more. `DB_POOL_RECYCLE` must be -1 or more.

---

## 5. Running the Application

From the project root (`Cypher-AI-main/`):

**Option 1: run the module**

```bash
python -m backend.app.main
```

The module reads `HOST`, `PORT`, and `DEBUG` from settings.

**Option 2: run uvicorn directly**

```bash
python -m uvicorn backend.app.main:app --reload
```

Always run from the project root (`Cypher-AI-main/`). The modules import each other with the `backend.` prefix, so `python -m uvicorn app.main:app` from inside `backend/` fails with `ModuleNotFoundError: No module named 'backend'`.

Then open:

- API docs (Swagger UI): <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>
- ReDoc: <http://127.0.0.1:8000/redoc>

The app starts even if PostgreSQL is not reachable. The engine connects lazily, and `/api/v1/health/ready` reports the database state.

---

## 6. API Endpoints

### 6.1 Health endpoints

| Method | Path                  | Description                              | Response                               |
|--------|-----------------------|------------------------------------------|----------------------------------------|
| `GET`  | `/health`             | Root health check                        | `{"status":"ok","app":...,"version":...}` |
| `GET`  | `/api/v1/health`      | Versioned health check                   | Same shape as `/health`                |
| `GET`  | `/api/v1/health/live` | Liveness check (no database query)       | `{"status":"alive","app":...,"version":...,"database_lifecycle":...}` |
| `GET`  | `/api/v1/health/ready`| PostgreSQL readiness check               | See below                              |

**Readiness: database available (HTTP 200)**

```json
{
  "status": "ready",
  "database": "connected"
}
```

**Readiness: database unavailable (HTTP 503)**

```json
{
  "error": {
    "code": "DATABASE_UNAVAILABLE",
    "message": "Database unavailable",
    "status": 503
  }
}
```

The 503 response does not show connection strings, passwords, or internal exception text.

### 6.2 Base v1 endpoints

| Method | Path          | Description              | Response                                                   |
|--------|---------------|--------------------------|------------------------------------------------------------|
| `GET`  | `/api/v1/`    | API root                 | `{"success":true,"data":{"message":"Cypher-AI API v1"}}`   |
| `GET`  | `/api/v1/info`| API information          | `{"success":true,"data":{"version":"v1","status":"operational"}}` |

### 6.3 Response and error format

Successful endpoints that use `BaseResponse` return:

```json
{
  "success": true,
  "data": {}
}
```

All errors use one shape:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Short message",
    "status": 400
  }
}
```

Validation errors (422) add an `errors` list. Each item has `loc`, `msg`, and `type`. The rejected input is removed so request bodies do not appear in the response.

| Status | Code                  | Raised by                                   |
|--------|-----------------------|---------------------------------------------|
| 400    | `BAD_REQUEST`         | `BadRequestException`                       |
| 401    | `UNAUTHORIZED`        | `UnauthorizedException`                     |
| 403    | `FORBIDDEN`           | `ForbiddenException`                        |
| 404    | `NOT_FOUND`           | `NotFoundException`, unknown route           |
| 405    | `METHOD_NOT_ALLOWED`  | Wrong HTTP method                           |
| 409    | `CONFLICT`            | `ConflictException`, database constraint    |
| 422    | `VALIDATION_ERROR`    | Invalid request data                        |
| 429    | `TOO_MANY_REQUESTS`   | `TooManyRequestsException`                  |
| 500    | `INTERNAL_ERROR`      | Unhandled error, response schema mismatch   |
| 503    | `SERVICE_UNAVAILABLE` | `ServiceUnavailableException`               |
| 503    | `DATABASE_ERROR`      | Database operation failure                  |

Example validation error response (HTTP 422):

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed",
    "status": 422,
    "errors": [
      {
        "loc": ["body", "count"],
        "msg": "Field required",
        "type": "missing"
      }
    ]
  }
}
```

Unknown status codes from `HTTPException` use the code `HTTP_ERROR`.

Error handling rules:

- Unhandled errors and database errors log the details on the server and return a generic message.
- SQL text, credentials, and internal exception text are never sent to the client.
- `UnauthorizedException` accepts headers, for example `WWW-Authenticate`.
- `ApiException` accepts `headers` and `errors` when an endpoint needs them.
- Validation errors keep only `loc`, `msg`, and `type`.
- Errors in 5xx responses are logged with the method, path, and exception type.
- Pydantic `ValidationError` raised in application code returns the same 422 body. This covers `validate_request`, dependencies, and service functions.

### 6.4 Request validation

The request system lives in `backend/core/schemas/`. Every JSON request body inherits from `BaseRequest`. The base class gives all requests the same rules:

- Unknown fields are rejected with HTTP 422 (`extra_forbidden`).
- Text values lose spaces at the start and end (`" gene "` becomes `"gene"`).
- `ShortText` is a text value with 1 to 255 characters after trimming. Empty text or text with only spaces fails with HTTP 422.
- Field rules come from Pydantic types, `Field` limits, and `@field_validator`.

Example request model:

```python
from pydantic import Field, field_validator

from backend.core.requests import BaseRequest, ShortText


class CreateItemRequest(BaseRequest):
    name: ShortText
    count: int = Field(default=1, ge=1, le=10)

    @field_validator("count")
    @classmethod
    def _limit_count(cls, value: int) -> int:
        if value > 5:
            raise ValueError("count must be 5 or less")
        return value
```

Use it in an endpoint:

```python
@router.post("/items")
async def create_item(payload: CreateItemRequest) -> BaseResponse:
    return BaseResponse(data=payload.model_dump())
```

Use `validate_request(CreateItemRequest, data)` when data did not come from FastAPI body validation, for example from a worker or a service function. It raises Pydantic `ValidationError`. The registered `pydantic_validation_error_handler` changes it to HTTP 422 with the standard error body. No code is needed in the endpoint.

A valid request reaches the endpoint. A bad request never reaches it. The client gets HTTP 422 `VALIDATION_ERROR` with the `errors` list, and the endpoint code does not run.

`PaginationRequest` adds two common fields: `limit` (1 to 100, default 20) and `offset` (0 or more, default 0).

Use nested request models and `Literal` fields when an endpoint needs them. A bad nested value returns 422 with a full `loc`, for example `["body", "items", "1", "name"]`.

No existing endpoint takes a request body today. All current endpoints are `GET` routes. The request system is ready for the endpoints added in later tasks.

### 6.5 Response validation

Every endpoint uses an explicit response schema through `response_model`. FastAPI checks the returned data and serializes it with the schema before it sends the response.

- A valid response is converted to JSON from the schema.
- A wrong field type, a missing required field, or an unknown field fails response validation.
- The handler logs the method, path, and safe error details (`loc`, `msg`, `type`) on the server.
- The client gets HTTP 500 `INTERNAL_ERROR` with the generic message. Invalid data is never returned as a success.
- Response error logs never include response values.

Existing endpoint response models:

| Endpoint | `response_model` |
|----------|------------------|
| `GET /health` | `HealthResponse` |
| `GET /api/v1/health` | `HealthResponse` |
| `GET /api/v1/` | `APIRootResponse` |
| `GET /api/v1/info` | `APIInfoResponse` |
| `GET /api/v1/health/ready` | `ReadinessResponse` |
| `GET /api/v1/genes/{gene_id}` | `GeneOverviewResponse` |
| `GET /api/v1/genes/{gene_id}/history` | `GeneLookupHistoryResponse` |
| `GET /api/v1/proteins/{accession}` | `ProteinResponse` |
| `GET /api/v1/health/providers` | `ProvidersHealthResponse` |

Services return schema objects. Routes do not return dictionaries or database objects.

---

## 7. Folder Reference

### `backend/app/`

| File        | Responsibility |
|-------------|----------------|
| `main.py`   | Builds the FastAPI app. Registers the error handlers, CORS, lifespan, routers, and the root `/health` endpoint. Also replaces the default 404 response with the standard error body. Exports `create_application()` and the shared `app` instance. |

Use `create_application()` in tests that need a clean app instance. Use `app` for normal runs.

### `backend/core/`

| File               | Responsibility |
|--------------------|----------------|
| `config.py`        | Static constants: `API_VERSION`, `API_V1_STR`, default app name, version, host, and port. |
| `settings.py`      | `CypherAISettings` model and the cached `get_settings()` accessor. Includes PostgreSQL settings, config validation, and the `async_database_url` property. |
| `logging.py`       | `setup_logging()` and `get_logger(name)`. One log format for the whole app. |
| `exceptions.py`    | API error classes and all error handlers. See the tables below. |
| `requests.py`      | Short import path for `BaseRequest`, `PaginationRequest`, `ShortText`, and `validate_request()`. The models are defined in `schemas/`. |
| `schemas/`         | Pydantic schema package. See the table below. |
| `dependencies.py`  | Shared FastAPI dependencies. `get_app_settings` returns the settings singleton. |
| `lifecycle.py`     | `create_lifespan(app)`. Startup sets up logging, logs the configuration, and runs database startup. Shutdown logs and runs database shutdown. |

Schemas in `backend/core/schemas/`:

| File | Responsibility |
|------|----------------|
| `base.py` | `BaseSchema` (rejects unknown fields, trims text), `BaseRequest`, and `validate_request()`. |
| `common.py` | `ShortText`, `PaginationRequest`, and `PaginationMeta`. |
| `response.py` | `BaseResponse`, `ErrorDetail`, `ErrorResponse`, `MessageData`, `APIRootResponse`, `APIInfoData`, `APIInfoResponse`. |
| `health.py` | `HealthResponse`, `LivenessResponse`, and `ReadinessResponse`. |
| `__init__.py` | Re-exports all schemas. Import from `backend.core.schemas`. |

Schema rules:

- Request schemas inherit from `BaseRequest`. Response schemas inherit from `BaseSchema`.
- Request and response schemas are separate classes. No class is used for both.
- Schemas are separate from SQLAlchemy models. No database model is returned from an endpoint.
- Every schema rejects unknown fields. An unexpected request field gives 422. An unexpected response field gives 500 through the error handler, so a leak is not hidden.
- Only add a schema when an endpoint or service uses it. Do not add empty domain schema files.

Exception classes in `exceptions.py`:

| Class | Status | Default code |
|-------|--------|--------------|
| `ApiException` | any | `INTERNAL_ERROR` (override with `error_code`) |
| `BadRequestException` | 400 | `BAD_REQUEST` |
| `UnauthorizedException` | 401 | `UNAUTHORIZED` |
| `ForbiddenException` | 403 | `FORBIDDEN` |
| `NotFoundException` | 404 | `NOT_FOUND` |
| `ConflictException` | 409 | `CONFLICT` |
| `TooManyRequestsException` | 429 | `TOO_MANY_REQUESTS` |
| `ServiceUnavailableException` | 503 | `SERVICE_UNAVAILABLE` |

Error handlers in `exceptions.py`, registered in `main.py`:

| Handler | Catches | Response |
|---------|---------|----------|
| `http_exception_handler` | `HTTPException`, Starlette HTTP errors | Status from the error, code from the status map |
| `validation_exception_handler` | `RequestValidationError` | 422 `VALIDATION_ERROR` with safe `errors` |
| `pydantic_validation_error_handler` | Pydantic `ValidationError` from app code | 422 `VALIDATION_ERROR` with safe `errors` |
| `response_validation_exception_handler` | `ResponseValidationError` | 500 `INTERNAL_ERROR`, logs method, path, and safe error details |
| `api_exception_handler` | `ApiException` and subclasses | Status and code from the exception |
| `integrity_error_handler` | SQLAlchemy `IntegrityError` | 409 `CONFLICT` |
| `database_exception_handler` | Other SQLAlchemy errors | 503 `DATABASE_ERROR` |
| `generic_exception_handler` | Any other exception | 500 `INTERNAL_ERROR` |

### `backend/core/database/`

| File          | Responsibility |
|---------------|----------------|
| `__init__.py` | Public imports: `Base`, `get_engine`, `dispose_engine`, `get_session_factory`, `get_db`, `create_engine_from_settings`. |
| `base.py`     | `Base`, the shared SQLAlchemy declarative base for all models. |
| `engine.py`    | Creates one async engine from settings and holds it for the whole process. Disposes it on shutdown. |
| `lifecycle.py` | Database startup and shutdown manager. Tracks state (`new`, `started`, `stopped`), builds the engine and session factory, creates missing tables best-effort, and disposes the engine on shutdown. |
| `session.py`   | Builds the async session factory and defines the `get_db` FastAPI dependency. |

Database rules:

- The app creates the engine once. It does not create an engine per request.
- Each request gets its own session.
- `get_db` rolls back the session if the request raises.
- `get_db` always closes the session.
- The engine disposes on application shutdown.

### `backend/api/`

| File           | Responsibility |
|----------------|----------------|
| `__init__.py`  | Exports `v1_router` and the central `api_router`. |
| `router.py`    | Central API router. Registers the v1 router. Add new versions here. |
| `v1/__init__.py` | Re-exports the aggregated v1 `router`. |
| `v1/router.py` | Aggregates the v1 domain routers (routes, health, genes, proteins, diseases, pathways). |
| `v1/routes.py` | Defines `GET /`, `/info`, and `/health`. Each route sets `response_model` and returns a schema object from a service function. |
| `v1/health.py` | Defines `GET /health/live` and `GET /health/ready` with `response_model=LivenessResponse` and `ReadinessResponse`. Uses the `get_db` dependency and calls the service functions. |
| `v1/genes.py`, `v1/proteins.py` | Async domain endpoints. Gene lookup runs Ensembl, NCBI, and UniProt requests concurrently and stores a lookup record through the async database session. |
| `v1/diseases.py`, `v1/pathways.py` | Domain routers with their own prefix and tag. Endpoints are added in later tasks. |

API rules:

- Endpoints stay thin. They call service functions and return schema objects.
- Every endpoint sets an explicit `response_model`.
- Database access comes through dependencies. Endpoints do not open sessions directly.
- Error responses use the shared error envelope.

### `backend/services/`

| File | Responsibility |
|------|----------------|
| `system.py` | Business logic for the existing system endpoints: `build_api_root()`, `build_api_info()`, `build_health()`, `build_liveness()`, and `check_database_ready()`. Each function returns a response schema object. |
| `genes.py` | Concurrent external provider lookup, partial failure handling, lookup history, and best-effort async database logging. |
| `providers/` | Async Ensembl, NCBI, and UniProt clients. They reuse the shared HTTP client, apply timeouts, enforce per-provider rate limits, retry temporary failures with backoff, use a circuit breaker, share duplicate in-flight requests, and expose availability checks. |
| `background.py` | Bounded in-process background task manager for future long-running work. It is not a distributed queue. |

Routes pass validated input to service functions. Services do not build HTTP responses. They return schema objects or raise `ApiException` for API errors.

### `backend/cypher.py` and `cypher.py` (root)

The original script is kept unchanged. See [Known Limitations](#10-known-limitations).

### `tests/`

See [Testing](#9-testing).

---

## 8. Database Usage

### 8.1 Add a model

```python
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
```

### 8.2 Use a session in an endpoint

```python
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.schemas import BaseResponse

router = APIRouter()


@router.get("/projects/count")
async def count_projects(db: AsyncSession = Depends(get_db)) -> BaseResponse:
    result = await db.execute(text("SELECT count(*) FROM projects"))
    return BaseResponse(data={"count": result.scalar_one()})
```

### 8.3 Use a session outside FastAPI

```python
from backend.core.database import get_session_factory


async def read_projects():
    factory = get_session_factory()
    async with factory() as session:
        result = await session.execute(text("SELECT 1"))
        return result.scalar_one()
```

### 8.4 Engine lifetime

- `get_engine()` returns the shared engine. It creates the engine on first use.
- `dispose_engine()` closes the pool and clears the shared engine.
- The lifespan calls `dispose_engine()` on shutdown.
- `get_session_factory()` rebuilds its factory if the engine was replaced.

---

## 9. Testing

Run all tests from the project root:

```bash
python -m pytest
```

Show the short summary:

```bash
python -m pytest -o addopts=""
```

### 9.1 Test database

Integration tests need an isolated PostgreSQL database. Set it with `TEST_DATABASE_URL`:

```env
TEST_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:55432/cypher_ai_test
```

If `TEST_DATABASE_URL` is not set, the tests use this default:

```text
postgresql+asyncpg://postgres@127.0.0.1:55432/cypher_ai_test
```

The tests create and drop their own temporary tables (`_cypher_test_*`). They do not touch production data.

### 9.2 Start an isolated test database (local)

Create a temporary PostgreSQL cluster:

```bash
PGBIN="/c/Program Files/PostgreSQL/16/bin"

"$PGBIN/initdb.exe" -D "C:/cypher_pgtest_data" -U postgres -A trust -E UTF8
"$PGBIN/pg_ctl.exe" -D "C:/cypher_pgtest_data" \
  -o "-p 55432 -c listen_addresses=127.0.0.1" \
  -l "C:/cypher_pgtest_data/server.log" start
"$PGBIN/createdb.exe" -h 127.0.0.1 -p 55432 -U postgres cypher_ai_test
```

Stop it:

```bash
"$PGBIN/pg_ctl.exe" -D "C:/cypher_pgtest_data" -m fast stop
```

### 9.3 Skip behavior

If the test database is unreachable, the 8 integration tests are skipped with a clear message:

```text
PostgreSQL integration tests blocked: cannot connect to test database ... (ConnectionRefusedError).
Set TEST_DATABASE_URL to an isolated test database.
```

A skipped test is not proof of real database connectivity.

### 9.4 Test groups

| File                          | Type        | What it checks |
|-------------------------------|-------------|----------------|
| `test_exceptions.py`          | Unit        | Error format for 404, 405, all exception classes, headers, hidden validation input, response schema failure, database errors, and unhandled 500. |
| `test_requests.py`            | Unit        | `BaseRequest` rules, `ShortText`, pagination limits, `Literal` values, nested models, `model_validator`, `validate_request`, 422 body errors, hidden secrets, and the Pydantic `ValidationError` handler. |
| `test_schemas.py`             | Unit        | Schema base rules, common schemas, response model fields and nested data, endpoint response models in OpenAPI, services, and safe logged 500 for response failures. |
| `test_database_config.py`     | Unit        | Settings loading, URL building, password encoding, `.env.example` keys, and rejected invalid values. |
| `test_database_engine.py`     | Unit        | Engine creation, asyncpg dialect, singleton engine, session factory, `Base` models. |
| `test_database_session.py`    | Unit        | `get_db` yields a session, closes it, rolls back on error, survives rollback errors, creates a session per request. |
| `test_database_integration.py`| Integration | Real `SELECT 1`, session close, commit and rollback, `get_db` rollback, pool cleanup. |
| `test_health_ready.py`        | Unit + Integration | Readiness 200 and safe 503, unreachable database, Day 1 endpoints, lifespan engine dispose. |
| `tests/core/`                 | Unit        | Request context, middleware, logging, config, and dependencies. |
| `tests/services/`             | Unit        | System service helpers, including liveness. |
| `tests/database/`             | Unit        | Database lifecycle manager. |
| `tests/health/`               | Unit        | Health and readiness endpoints with the database lifecycle. |
| `test_app_init.py`, `test_config.py`, `test_health.py`, `test_routing.py`, `test_startup.py`, `test_docs_openapi.py` | Unit | Application setup, routing, health, docs, and startup logs. |

Current result: **193 passed, 9 skipped** when the test database is unavailable. More tests pass when PostgreSQL is reachable.

`pytest.ini` sets `testpaths = tests`, `addopts = -q`, and `asyncio_mode = auto`.

---

## 10. Known Limitations

- **`cypher.py` does not run.** The script imports `xgboost`, which is not installed, and has syntax errors (`from xgboost import xg`, `sypmy`). The repository keeps the file unchanged. This does not affect the FastAPI backend.
- **No migration tool yet.** The app creates missing tables for registered models at startup in a best-effort step. Add a migration tool before production schema changes.
- **In-process reliability state.** Provider metrics, circuit breakers, rate limits, and background tasks live in one process. Use a shared store or queue if you run several workers.
- **Unused security settings.** `SECRET_KEY` and `ACCESS_TOKEN_EXPIRE_MINUTES` are loaded but not used yet.
- **Pydantic warnings.** The `Field(env=...)` style causes deprecation warnings in Pydantic 2. The settings still work.
- **Out of scope for Day 2.** Gene or protein schemas, Neo4j, BioCypher, ChromaDB, vector retrieval, GraphRAG, agents, and analysis algorithms are not part of this code.
