"""Pytest fixtures providing isolated temporary SQLite databases and clean settings."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

import pytest

from config.settings import Settings, reset_settings
from src.database.session import DatabaseManager, reset_db_manager
from src.pipeline import SecurityPipelineService


@pytest.fixture
def test_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """Create isolated settings using a temporary SQLite DB and no external API keys."""
    db_file = tmp_path / "test_drone_security.db"
    thumb_dir = tmp_path / "thumbnails"
    upload_dir = tmp_path / "uploads"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("HUGGINGFACEHUB_API_TOKEN", "")
    monkeypatch.setenv("VLM_PROVIDER", "auto")
    monkeypatch.setenv("AGENT_PROVIDER", "auto")
    monkeypatch.setenv("THUMBNAIL_DIR", str(thumb_dir))
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))

    reset_settings()
    reset_db_manager()
    settings = Settings()
    settings.ensure_directories()
    yield settings
    reset_db_manager()
    reset_settings()


@pytest.fixture
def db_manager(test_settings: Settings) -> Iterator[DatabaseManager]:
    """Provide an isolated DatabaseManager per test."""
    mgr = DatabaseManager(database_url=test_settings.database_url)
    yield mgr
    mgr.engine.dispose()


@pytest.fixture
def pipeline(db_manager: DatabaseManager, test_settings: Settings) -> SecurityPipelineService:
    """Provide a full SecurityPipelineService wired to the isolated test DB."""
    return SecurityPipelineService(db_manager=db_manager, settings=test_settings)
