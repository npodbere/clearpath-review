from fastapi.testclient import TestClient

from app.config import normalize_database_url
from app.main import app


def test_health_reports_api_and_db():
    body = TestClient(app).get("/api/health").json()
    assert body["api"] == "ok"
    assert body["db"]["ok"] is True, body


def test_database_url_gets_psycopg_driver():
    assert normalize_database_url("postgresql://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    assert normalize_database_url("postgres://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert normalize_database_url("postgresql+psycopg://x") == "postgresql+psycopg://x"
