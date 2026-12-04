"""Test setup: a separate database (clearpath_test), migrated from scratch once per test run,
so tests never touch the demo data. Each test gets a session and the tables are emptied after."""

import os
from collections.abc import Iterator

# Before the app reads its settings: tests run as development, with the demo endpoints on,
# whatever the shell or a local .env says.
os.environ["ENVIRONMENT"] = "test"
os.environ["DEMO_MODE"] = "true"

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings, normalize_database_url
from app.models import Base

POSTGRES_MAX_IDENTIFIER_BYTES = 63


def derive_test_database_name(app_database: str) -> str:
    """The test database name for an app database, guaranteed not to be the app database.

    The test setup DROPs this database, so it must never resolve to the real one. Postgres
    silently truncates names longer than 63 bytes: for a 63-byte app database name,
    "<name>_test" would be cut back to the app database's own name.
    """
    name = f"{app_database}_test"
    if len(name.encode()) > POSTGRES_MAX_IDENTIFIER_BYTES:
        raise ValueError(
            f"Test database name {name!r} is longer than {POSTGRES_MAX_IDENTIFIER_BYTES} bytes, so "
            "Postgres would truncate it (possibly to the app database's name). Use a shorter "
            "database name in DATABASE_URL."
        )
    if name == app_database:
        raise ValueError("The test database name must differ from the app database name.")
    return name


APP_URL = make_url(normalize_database_url(get_settings().database_url))
TEST_URL = APP_URL.set(database=derive_test_database_name(APP_URL.database))


def _recreate_test_database() -> None:
    # Checked again right before the destructive SQL, in case TEST_URL was changed.
    assert TEST_URL.database == derive_test_database_name(APP_URL.database) != APP_URL.database
    admin = create_engine(APP_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_URL.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{TEST_URL.database}"'))
    admin.dispose()


def _alembic_config() -> Config:
    config = Config("alembic.ini")
    config.attributes["database_url"] = TEST_URL.render_as_string(hide_password=False)
    return config


def _empty_tables(s: Session) -> None:
    # TRUNCATE, not DELETE: the audit trail's append-only trigger blocks row deletes by design.
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    s.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def test_engine():
    _recreate_test_database()
    command.upgrade(_alembic_config(), "head")
    engine = create_engine(TEST_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def session(test_engine) -> Iterator[Session]:
    factory = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    with factory() as s:
        yield s
        s.rollback()
        _empty_tables(s)
        s.commit()


@pytest.fixture
def seeded(session):
    """People, roles and the first three sample submissions (no history), fresh for each test."""
    from app.seed import seed

    seed(session, with_history=False)
    return session


@pytest.fixture
def alembic_config() -> Config:
    return _alembic_config()


@pytest.fixture
def client(session):
    """API client whose requests use the test database session."""
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app

    app.dependency_overrides[get_session] = lambda: session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_session, None)
