"""Tests for backend health check and settings configuration."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.session import check_database_connection, get_db


def test_health_check_returns_ok_when_database_connected(client: TestClient) -> None:
    """Health endpoint returns 200 OK when database probe succeeds."""
    fake_db = MagicMock()
    fake_db.execute.return_value = 1

    def override_get_db():
        yield fake_db

    client.app.dependency_overrides[get_db] = override_get_db
    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["service"] == "KhmerDictation"


def test_health_check_returns_503_when_database_unavailable(client: TestClient) -> None:
    """Health endpoint returns 503 when database probe raises SQLAlchemyError."""
    fake_db = MagicMock()
    fake_db.execute.side_effect = OperationalError("SELECT 1", {}, Exception("down"))

    def override_get_db():
        yield fake_db

    client.app.dependency_overrides[get_db] = override_get_db
    response = client.get("/api/health")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"] == "unavailable"


def test_check_database_connection_handles_sqlalchemy_error() -> None:
    """check_database_connection returns False on SQLAlchemyError."""
    fake_db = MagicMock()
    fake_db.execute.side_effect = OperationalError("SELECT 1", {}, Exception("refused"))
    assert check_database_connection(fake_db) is False


def test_settings_builds_database_uri_and_parses_cors() -> None:
    """Settings constructs PostgreSQL URI and parses comma-separated CORS origins."""
    settings = Settings(
        _env_file=None,
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p",
        POSTGRES_DB="db",
        POSTGRES_HOST="pg",
        POSTGRES_PORT=5433,
        DATABASE_URL=None,
        CORS_ORIGINS="http://localhost:5173, https://example.com ",
    )
    assert settings.sqlalchemy_database_uri == "postgresql+psycopg://u:p@pg:5433/db"
    assert settings.cors_origins == ["http://localhost:5173", "https://example.com"]
