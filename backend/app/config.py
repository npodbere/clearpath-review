from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-not-a-secret-change-me-in-production"
MIN_PRODUCTION_SECRET_LENGTH = 32
# Only these values relax the production checks. Anything else, including a missing or
# mistyped ENVIRONMENT, is treated as production: a forgotten setting fails closed.
DEVELOPMENT_ENVIRONMENTS = frozenset({"development", "dev", "local", "test"})


class Settings(BaseSettings):
    """App settings, read from environment variables (and a local .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Production unless explicitly a development value (see DEVELOPMENT_ENVIRONMENTS).
    environment: str = "production"
    database_url: str = "postgresql+psycopg://clearpath:clearpath@localhost:5433/clearpath"
    # Built React app. Served by FastAPI when it exists, so production is one service.
    frontend_dist: str = "../frontend/dist"

    # Signs session tokens. The default is for local development only: production refuses it.
    jwt_secret: str = DEV_JWT_SECRET
    token_ttl_hours: int = 8

    # The demo's open sign-in (pick any person) and "Reset demo". Off unless turned on, so a
    # real deployment can't mint tokens for anyone; there, SSO issues the tokens instead.
    demo_mode: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() not in DEVELOPMENT_ENVIRONMENTS


class InsecureProductionSettings(RuntimeError):
    pass


def check_production_settings(settings: Settings) -> None:
    """Fail loudly at startup instead of running production with a public or weak secret."""
    if not settings.is_production:
        return
    if settings.jwt_secret == DEV_JWT_SECRET:
        raise InsecureProductionSettings("JWT_SECRET is not set: production can't use the development default.")
    if len(settings.jwt_secret) < MIN_PRODUCTION_SECRET_LENGTH:
        raise InsecureProductionSettings(
            f"JWT_SECRET is too short: use at least {MIN_PRODUCTION_SECRET_LENGTH} characters, e.g. "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def normalize_database_url(url: str) -> str:
    """Railway and most hosts give `postgresql://...`; SQLAlchemy needs the psycopg driver named."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url
