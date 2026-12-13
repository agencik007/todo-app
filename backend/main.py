"""
Todo API - Main application entry point.

A simple Todo application API built with FastAPI.
"""

import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import Connection, text
from sqlalchemy import inspect as sa_inspect
from starlette.middleware.sessions import SessionMiddleware

from config.database import Base, engine
from config.rate_limit import create_limiter
from routes import (
    auth_router,
    categories_router,
    oauth_router,
    push_router,
    todo_router,
    users_router,
)
from routes.auth import SECURE_COOKIES
from services.auth_service import SECRET_KEY
from services.embedder import warm_up_embedder
from services.suggestion_service import catalog_space

logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


def _split_env_list(var_name: str) -> list[str]:
    """
    Parse a comma-separated env var into a list of non-empty values.

    Raises:
        RuntimeError: If the variable is unset or contains no usable values
            (e.g. a trailing comma left it empty after stripping).
    """
    raw = os.getenv(var_name)
    if not raw:
        raise RuntimeError(f"{var_name} must be set (comma-separated list).")

    values = [v.strip() for v in raw.split(",") if v.strip()]
    if not values:
        raise RuntimeError(f"{var_name} must contain at least one value.")

    return values


# Constants
UPLOAD_DIR = "uploadedFiles"
ALLOWED_HOSTS = _split_env_list("ALLOWED_HOSTS")
CORS_ORIGINS = _split_env_list("CORS_ORIGINS")


# Arbitrary key for the Postgres advisory lock that serialises the schema
# bootstrap below across uvicorn workers.
SCHEMA_BOOTSTRAP_LOCK_ID = 4_712_903


def _ensure_alembic_stamped(conn: Connection) -> None:
    """
    Stamp the database at the current Alembic head if it doesn't have
    version tracking yet (e.g. it was just bootstrapped by create_all()
    below, on a fresh install).

    Without this, `alembic upgrade head` would later try to re-run every
    migration from scratch - including CREATE TABLE statements for tables
    create_all() already made - and fail with "already exists" errors.

    Writes through the app's own connection (not Alembic's env.py, which
    resolves its own DATABASE_URL from the environment and could target a
    different database than `engine` does, e.g. in tests where `engine` is
    swapped for a dedicated test database). Alembic's ScriptDirectory is
    only used to read the head revision id from the migration files - it
    doesn't touch any database.
    """
    if "alembic_version" in sa_inspect(conn).get_table_names():
        return

    from alembic.config import Config as AlembicConfig
    from alembic.script import ScriptDirectory

    try:
        alembic_cfg = AlembicConfig(str(Path(__file__).parent / "alembic.ini"))
        head_revision = ScriptDirectory.from_config(alembic_cfg).get_current_head()
        if head_revision is None:
            return

        # Savepoint: a failure here must not roll back create_all() as well.
        with conn.begin_nested():
            conn.execute(
                text(
                    "CREATE TABLE alembic_version ("
                    "version_num VARCHAR(32) NOT NULL, "
                    "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
                )
            )
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                {"rev": head_revision},
            )
    except Exception:
        logger.exception("Failed to stamp Alembic revision after create_all()")


def _bootstrap_schema() -> None:
    """
    Create missing tables and stamp Alembic, one process at a time.

    Every uvicorn worker runs the lifespan, so on an empty database several
    of them would race through create_all() and fail with duplicate-key
    errors on the enum types and tables. The transaction-scoped advisory
    lock makes the others wait; they then find the schema already there.
    """
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(
                text("SELECT pg_advisory_xact_lock(:lock_id)"),
                {"lock_id": SCHEMA_BOOTSTRAP_LOCK_ID},
            )
        Base.metadata.create_all(bind=conn)
        _ensure_alembic_stamped(conn)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler - runs on startup and shutdown."""
    # Startup: Create database tables
    _bootstrap_schema()
    # Load the embedding model and the catalogue vectors in the background so
    # the first suggestion doesn't wait for them; tests never load the model.
    if os.getenv("TESTING") != "1":
        warm_up_embedder(after=catalog_space)
    yield
    # Shutdown: Cleanup if needed


# Only expose interactive API docs outside production.
DEBUG = os.getenv("DEBUG", "False").lower() == "true"

# Create FastAPI app
app = FastAPI(
    title="Todo API",
    description="A simple Todo application API built with FastAPI",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if DEBUG else None,
    redoc_url="/redoc" if DEBUG else None,
    openapi_url="/openapi.json" if DEBUG else None,
)

# Initialize rate limiter
limiter = create_limiter(get_remote_address)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    """Handle rate limit exceeded errors."""
    return _rate_limit_exceeded_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Override the default validation exception handler to return error codes
    compatible with the frontend's API message system.
    """
    errors = exc.errors()

    # Check if any error message contains an AUTH_, TODO_, USER_, CATEGORY_ or PUSH_ code
    for error in errors:
        msg = error.get("msg", "")
        # Regex to find our API message codes in the Pydantic error message
        # (e.g. "Value error, AUTH_PASSWORD_TOO_COMMON")
        match = re.search(r"(AUTH_|TODO_|USER_|CATEGORY_|PUSH_)\w+", msg)
        if match:
            message_code = match.group(0)
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                content={"detail": {"messageCode": message_code}},
            )

    # Fallback to default behavior
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": errors},
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = (
        "max-age=31536000; includeSubDomains"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https://fastapi.tiangolo.com; "
        "connect-src 'self' https://cdn.jsdelivr.net;"
    )
    return response


# Temporary OAuth state for social login (state, nonce, return path) in its own
# short-lived signed cookie, separate from the refresh cookie. Lax, not Strict:
# a Strict cookie is not sent on the provider's redirect back.
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="oauth_state",
    max_age=600,
    path="/auth",
    same_site="lax",
    https_only=SECURE_COOKIES,
)

# Trusted Host Middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=ALLOWED_HOSTS,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount uploaded files directory
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# Include routers
app.include_router(auth_router)
app.include_router(oauth_router)
app.include_router(todo_router)
app.include_router(users_router)
app.include_router(categories_router, prefix="/categories")
# LEGACY-GROUPS: the old path, for a frontend released before the rename
app.include_router(categories_router, prefix="/groups", include_in_schema=False)
app.include_router(push_router)


@app.get("/", tags=["health"])
async def root():
    """Root endpoint - API status check."""
    return {"message": "Todo API is running!"}


@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint for monitoring."""
    return {"status": "healthy"}
