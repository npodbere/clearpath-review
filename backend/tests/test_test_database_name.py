"""The test setup DROPs the test database, so its name must never resolve to the app database.
These tests only call the naming function: no database is touched."""

import pytest

from tests.conftest import POSTGRES_MAX_IDENTIFIER_BYTES, derive_test_database_name


def test_appends_test_suffix():
    assert derive_test_database_name("clearpath") == "clearpath_test"


def test_name_exactly_at_the_limit_is_allowed():
    app = "a" * (POSTGRES_MAX_IDENTIFIER_BYTES - len("_test"))  # 58 + 5 = 63 bytes
    assert len(derive_test_database_name(app).encode()) == POSTGRES_MAX_IDENTIFIER_BYTES


def test_name_one_byte_over_the_limit_is_rejected():
    app = "a" * (POSTGRES_MAX_IDENTIFIER_BYTES - len("_test") + 1)
    with pytest.raises(ValueError, match="longer than 63 bytes"):
        derive_test_database_name(app)


def test_63_byte_app_name_cannot_truncate_back_to_itself():
    # Postgres would cut "<63 chars>_test" back to the 63-char app name: the dangerous case.
    app = "a" * POSTGRES_MAX_IDENTIFIER_BYTES
    with pytest.raises(ValueError):
        derive_test_database_name(app)


def test_limit_counts_bytes_not_characters():
    # "é" is 2 bytes in UTF-8: 29 of them = 58 bytes, plus "_test" = 63 bytes: allowed.
    assert derive_test_database_name("é" * 29)
    with pytest.raises(ValueError):
        derive_test_database_name("é" * 30)  # 60 + 5 = 65 bytes
