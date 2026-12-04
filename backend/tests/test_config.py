"""Production refuses to start with a public or weak signing secret, and anything not
explicitly development counts as production."""

import pytest

from app.config import DEV_JWT_SECRET, InsecureProductionSettings, Settings, check_production_settings


def settings_from_env(monkeypatch, **env) -> Settings:
    """Settings as a deployment would read them: only these variables, no local .env file."""
    for name in ("ENVIRONMENT", "JWT_SECRET", "DEMO_MODE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def test_missing_environment_is_production(monkeypatch):
    settings = settings_from_env(monkeypatch)
    assert settings.is_production
    with pytest.raises(InsecureProductionSettings):
        check_production_settings(settings)


@pytest.mark.parametrize("value", ["", "  ", "prod", "staging", "developmnt", "production"])
def test_anything_but_a_development_value_is_production(monkeypatch, value):
    assert settings_from_env(monkeypatch, ENVIRONMENT=value).is_production


@pytest.mark.parametrize("value", ["development", "Development", " dev ", "local", "test"])
def test_development_values_relax_the_checks(monkeypatch, value):
    assert not settings_from_env(monkeypatch, ENVIRONMENT=value).is_production


def test_demo_mode_is_off_unless_turned_on(monkeypatch):
    assert settings_from_env(monkeypatch).demo_mode is False
    assert settings_from_env(monkeypatch, DEMO_MODE="true").demo_mode is True


def test_development_allows_the_default_secret():
    check_production_settings(Settings(environment="development"))


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, "short", "x" * 31])
def test_production_refuses_a_default_or_weak_secret(secret):
    with pytest.raises(InsecureProductionSettings):
        check_production_settings(Settings(environment="production", jwt_secret=secret))


def test_production_accepts_a_strong_secret():
    check_production_settings(Settings(environment="Production", jwt_secret="s" * 48))
