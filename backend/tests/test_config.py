"""Production refuses to start with a public or weak signing secret."""

import pytest

from app.config import DEV_JWT_SECRET, InsecureProductionSettings, Settings, check_production_settings


def test_development_allows_the_default_secret():
    check_production_settings(Settings(environment="development"))


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, "short", "x" * 31])
def test_production_refuses_a_default_or_weak_secret(secret):
    with pytest.raises(InsecureProductionSettings):
        check_production_settings(Settings(environment="production", jwt_secret=secret))


def test_production_accepts_a_strong_secret():
    check_production_settings(Settings(environment="Production", jwt_secret="s" * 48))
