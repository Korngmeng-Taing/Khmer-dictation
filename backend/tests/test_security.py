"""Tests for production hardening: hidden API docs and per-client rate limits."""

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.core.rate_limit import HANDWRITING_LIMIT, limiter
from app.main import create_app


def _blank_png_b64() -> str:
    """Small blank white canvas that the OCR pipeline short-circuits without model weights."""
    buf = io.BytesIO()
    Image.new("RGBA", (120, 60), (255, 255, 255, 255)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_docs_hidden_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    try:
        app = create_app()
        with TestClient(app) as client:
            assert client.get("/docs").status_code == 404
            assert client.get("/redoc").status_code == 404
            assert client.get("/openapi.json").status_code == 404
            # Health endpoint must keep working in production
            assert client.get("/api/health").status_code in (200, 503)
    finally:
        get_settings.cache_clear()


def test_docs_available_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    try:
        app = create_app()
        with TestClient(app) as client:
            assert client.get("/docs").status_code == 200
            assert client.get("/openapi.json").status_code == 200
    finally:
        get_settings.cache_clear()


def test_handwriting_endpoint_rate_limit(client: TestClient) -> None:
    """The CPU-heavy OCR endpoint returns 429 with a friendly detail once the limit is exceeded."""
    limit = int(HANDWRITING_LIMIT.split("/")[0])
    payload = {"image_base64": _blank_png_b64(), "multi_line": False}

    limiter.enabled = True
    limiter.reset()
    try:
        for _ in range(limit):
            res = client.post("/api/dictation/recognize-handwriting", json=payload)
            assert res.status_code == 200

        blocked = client.post("/api/dictation/recognize-handwriting", json=payload)
        assert blocked.status_code == 429
        assert "detail" in blocked.json()
        assert blocked.headers.get("retry-after")
    finally:
        limiter.enabled = False
        limiter.reset()
