"""Shared pytest fixtures for isolated database and FastAPI testing."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.services.auth_service import chat_rate_limiter, login_rate_limiter


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    db_file = tmp_path / "test_sensei.db"
    monkeypatch.setenv("SENSEI_DB_PATH", str(db_file))
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "test-embed")
    get_settings.cache_clear()
    login_rate_limiter.clear()
    chat_rate_limiter.clear()

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    login_rate_limiter.clear()
    chat_rate_limiter.clear()
    get_settings.cache_clear()
