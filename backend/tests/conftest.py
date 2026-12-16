# Set testing environment variable BEFORE any imports
# This disables rate limiting (config/rate_limit.py)
import os
from datetime import UTC, datetime
from urllib.parse import urlparse, urlunparse

os.environ["TESTING"] = "1"
os.environ["ALLOWED_HOSTS"] = "localhost,127.0.0.1,testserver"

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from config.database import Base, get_db
from config.oauth import OAuthProvider
from models.category import Category
from models.oauth_account import OAuthAccount
from models.todo import Todo
from models.user import User
from services.auth_service import hash_password
from services.embedder import (
    get_embedder,
    get_loaded_embedder,
    install_embedder,
    reset_embedder,
)
from services.oauth_providers import reset_clients
from tests.fakes import FakeEmbedder


def cleanup_db(db):
    """Utility function to clear all data from database."""
    try:
        # Delete items in reverse dependency order
        db.query(Todo).delete()
        db.query(Category).delete()
        db.query(User).delete()
        db.commit()
    except Exception:
        db.rollback()


def _resolve_test_database_url() -> str:
    """
    Resolve a database URL dedicated to the test suite.

    The `db_cleanup` fixture below wipes every row before each test, so tests
    must never run against the same database as the application. By default
    this derives a `<db>_test` database from DATABASE_URL; set
    TEST_DATABASE_URL explicitly to override (e.g. in CI).
    """
    explicit = os.getenv("TEST_DATABASE_URL")
    app_database_url = os.getenv("DATABASE_URL")

    if explicit:
        resolved = explicit
    else:
        if not app_database_url:
            raise RuntimeError(
                "DATABASE_URL or TEST_DATABASE_URL must be set to run the test suite."
            )
        parsed = urlparse(app_database_url)
        if not parsed.path or parsed.path == "/":
            raise RuntimeError(
                "Cannot derive a test database name from DATABASE_URL "
                f"({app_database_url!r}); set TEST_DATABASE_URL explicitly."
            )
        resolved = urlunparse(parsed._replace(path=parsed.path.rstrip("/") + "_test"))

    if app_database_url and resolved == app_database_url:
        raise RuntimeError(
            "Refusing to run tests: the resolved test database URL is identical "
            "to DATABASE_URL. Tests wipe all data on every run - set "
            "TEST_DATABASE_URL to a dedicated test database."
        )

    return resolved


def _ensure_database_exists(url: str) -> None:
    """Create the Postgres database referenced by `url` if it doesn't exist yet."""
    parsed = urlparse(url)
    if not parsed.scheme.startswith("postgresql"):
        return  # only Postgres needs an explicit CREATE DATABASE

    db_name = parsed.path.lstrip("/")
    maintenance_url = urlunparse(parsed._replace(path="/postgres"))
    maintenance_engine = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    try:
        with maintenance_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": db_name},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    finally:
        maintenance_engine.dispose()


TEST_DATABASE_URL = _resolve_test_database_url()
_ensure_database_exists(TEST_DATABASE_URL)

# Create test engine
test_engine = create_engine(TEST_DATABASE_URL)

# Create test session
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Create tables at module level
Base.metadata.create_all(bind=test_engine)

# Mock database configuration for tests
import config.database

config.database.engine = test_engine
config.database.SessionLocal = TestingSessionLocal


@pytest.fixture(scope="function", autouse=True)
def db_cleanup():
    """
    Clean up database before each test.
    This is an autouse fixture so it runs for every test.
    """
    db = TestingSessionLocal()
    try:
        cleanup_db(db)
        yield
    finally:
        db.close()


@pytest.fixture(scope="function", autouse=True)
def fake_embedder():
    """Never load the real model in tests.

    Both dependencies (get_embedder for suggestions, get_loaded_embedder for
    writes) and direct calls to them return the FakeEmbedder.
    """
    from main import app

    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    app.dependency_overrides[get_loaded_embedder] = lambda: FakeEmbedder()
    install_embedder(FakeEmbedder())
    yield
    reset_embedder()
    app.dependency_overrides.pop(get_embedder, None)
    app.dependency_overrides.pop(get_loaded_embedder, None)


OAUTH_ENV_VARS = (
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GITHUB_CLIENT_ID",
    "GITHUB_CLIENT_SECRET",
    "OAUTH_REDIRECT_BASE_URL",
    "GOOGLE_DISCOVERY_URL",
    "GITHUB_AUTHORIZE_URL",
    "GITHUB_TOKEN_URL",
    "GITHUB_API_URL",
)


@pytest.fixture(scope="function", autouse=True)
def no_oauth_env(monkeypatch):
    """Start every test with social login unconfigured.

    The test process runs in the dev container, which gets docker/docker.env:
    real provider keys there must not change test results.
    """
    for var in OAUTH_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(scope="function", autouse=True)
def fresh_oauth_clients():
    """Build provider clients anew: they are cached with the settings they read."""
    reset_clients()
    yield
    reset_clients()


@pytest.fixture(scope="function")
def test_db():
    """
    Create a fresh database session for each test function.
    """
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        # Final rollback/close for safety
        db.rollback()
        db.close()


@pytest.fixture(scope="function")
def client():
    """
    Test client fixture for FastAPI.

    This creates a test client that can make requests to our API
    without actually starting a server.
    """
    from fastapi.testclient import TestClient

    from main import app

    # Reset rate limiter storage to prevent rate limit issues between tests
    if hasattr(app.state, "limiter") and app.state.limiter:
        try:
            app.state.limiter.reset()
        except Exception:
            # Some limiter implementations don't have reset()
            # In that case, try to clear the storage directly
            if hasattr(app.state.limiter, "_storage"):
                app.state.limiter._storage = {}

    # Dependency override
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client

    # Clean up
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture(scope="function")
def test_user(test_db):
    """
    Create a test user for testing.

    Returns a User object that can be used in tests.
    """
    # Check if user already exists and delete it first
    existing_user = test_db.query(User).filter(User.email == "test@example.com").first()
    if existing_user:
        test_db.delete(existing_user)
        test_db.commit()

    # Create new user
    user = User(
        email="test@example.com",
        hashed_password=hash_password("testpassword123"),
        is_active=True,
        is_verified=True,
        email_proven_at=datetime.now(UTC),
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture(scope="function")
def authenticated_client(test_user):
    """
    Create an authenticated client for testing.

    Creates its own TestClient with all necessary dependency overrides.
    This bypasses OAuth2PasswordBearer token extraction completely.
    """
    from fastapi.testclient import TestClient

    from config.auth import (
        get_current_active_user,
        get_current_user,
        get_current_verified_user,
        todos_reader,
        todos_writer,
    )
    from main import app

    # Override get_db to use test database
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Overrides for current user
    async def override_get_current_user():
        return test_user

    async def override_get_current_active_user():
        if not test_user.is_active:
            from fastapi import HTTPException, status

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user"
            )
        return test_user

    async def override_get_current_verified_user():
        if not test_user.is_verified:
            from fastapi import HTTPException, status

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified"
            )
        return test_user

    # Apply all overrides
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_active_user] = override_get_current_active_user
    app.dependency_overrides[get_current_verified_user] = (
        override_get_current_verified_user
    )
    # Routes that also accept API tokens resolve the user the same way
    app.dependency_overrides[todos_reader] = override_get_current_verified_user
    app.dependency_overrides[todos_writer] = override_get_current_verified_user

    # Create client with all overrides applied
    with TestClient(app) as client:
        yield client

    # Clean up all overrides after test
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_active_user, None)
    app.dependency_overrides.pop(get_current_verified_user, None)
    app.dependency_overrides.pop(todos_reader, None)
    app.dependency_overrides.pop(todos_writer, None)


@pytest.fixture(scope="function")
def sample_todo(test_db, test_user):
    """
    Create a sample todo for testing.

    Returns a Todo object that can be used in tests.
    """
    todo = Todo(
        title="Test Todo",
        description="This is a test todo item",
        completed=False,
        user_id=test_user.id,
    )
    test_db.add(todo)
    test_db.commit()
    test_db.refresh(todo)
    return todo


@pytest.fixture(scope="function")
def sample_category(test_db, test_user):
    """
    Create a sample category for testing.
    """
    category = Category(name="Test Category", color="blue", user_id=test_user.id)
    test_db.add(category)
    test_db.commit()
    test_db.refresh(category)
    return category


@pytest.fixture(scope="function")
def second_user(test_db):
    """
    Create a second test user for isolation testing.
    """
    # Check if user already exists
    existing_user = (
        test_db.query(User).filter(User.email == "second@example.com").first()
    )
    if existing_user:
        test_db.delete(existing_user)
        test_db.commit()

    user = User(
        email="second@example.com",
        hashed_password=hash_password("testpassword123"),
        is_active=True,
        is_verified=True,
        email_proven_at=datetime.now(UTC),
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture(scope="function")
def passwordless_user(test_db):
    """A verified account with a proven email and no password."""
    user = User(
        email="passwordless@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        email_proven_at=datetime.now(UTC),
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture(scope="function")
def unproven_user(test_db):
    """
    A verified account whose mailbox was never proven to this app.

    Made through GitHub: no password and one linked identity.
    """
    user = User(
        email="unproven@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        email_proven_at=None,
        oauth_accounts=[
            OAuthAccount(
                provider=OAuthProvider.GITHUB,
                subject="12345",
                email="unproven@example.com",
            )
        ],
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)
    return user


@pytest.fixture(scope="function")
def second_authenticated_client(second_user):
    """
    Create an authenticated client for the second test user.
    """
    from fastapi.testclient import TestClient

    from config.auth import (
        get_current_active_user,
        get_current_user,
        get_current_verified_user,
        todos_reader,
        todos_writer,
    )
    from main import app

    # Override get_db to use test database
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Overrides for second_user
    async def override_get_current_user():
        return second_user

    async def override_get_current_active_user():
        return second_user

    async def override_get_current_verified_user():
        return second_user

    # Apply all overrides
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_active_user] = override_get_current_active_user
    app.dependency_overrides[get_current_verified_user] = (
        override_get_current_verified_user
    )
    # Routes that also accept API tokens resolve the user the same way
    app.dependency_overrides[todos_reader] = override_get_current_verified_user
    app.dependency_overrides[todos_writer] = override_get_current_verified_user

    # Create client
    with TestClient(app) as client:
        yield client

    # Clean up
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_active_user, None)
    app.dependency_overrides.pop(get_current_verified_user, None)
    app.dependency_overrides.pop(todos_reader, None)
    app.dependency_overrides.pop(todos_writer, None)
