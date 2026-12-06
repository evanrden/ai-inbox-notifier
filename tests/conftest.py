"""Shared test setup: every test gets its own empty database file."""

import sys
from pathlib import Path

import pytest

# The modules live in the project root, not in a package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", db)
    return db
