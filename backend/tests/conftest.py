"""Test setup: a separate database (clearpath_test), migrated from scratch once per test run,
so tests never touch the demo data. Each test gets a session and the tables are emptied after."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings, normalize_database_url
from app.models import Base

APP_URL = make_url(normalize_database_url(get_settings().database_url))
TEST_URL = APP_URL.set(database=f"{APP_URL.database}_test")


def _recreate_test_database() -> None:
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
def alembic_config() -> Config:
    return _alembic_config()
