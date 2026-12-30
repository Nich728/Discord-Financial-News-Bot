"""Shared test setup.

Env defaults are set before any bot module is imported, so importing
services.analysis (which builds an Anthropic client at import time) works
without real keys. setdefault keeps any value already in the environment.
Tests never make network calls.
"""
import os

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("DISCORD_BOT_TOKEN", "test-token")
os.environ["JEV_ENABLED"] = "false"

import pytest  # noqa: E402

import config  # noqa: E402


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point storage.db at a fresh SQLite file for one test."""
    from storage import db

    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    return db
