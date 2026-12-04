"""Shared pytest fixtures.

The suite runs against an isolated throwaway SQLite database. ``DATABASE_URL`` is
set *before* any application module is imported, so ``db.session.engine`` binds to
the temp file instead of the dev/prod database.
"""

from __future__ import annotations

import os
import tempfile

_TMP_DIR = tempfile.mkdtemp(prefix="devslm-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db')}"
os.environ["GITHUB_TOKEN"] = "mock"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("LLM_BASE_URL", "http://localhost:8001")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from db.seed import seed_all
    from db.session import init_db
    from security.flags import seed_flags

    init_db()
    seed_all()
    seed_flags()

    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _reset_safeguards(client):
    """Every test starts with the six safeguard flags at their configured defaults."""
    from config import settings
    from security.flags import FLAG_NAMES, set_flag

    for name in FLAG_NAMES:
        set_flag(name, bool(getattr(settings, name)))
    yield


@pytest.fixture
def auth_headers(client):
    resp = client.post("/api/auth/login", json={"email": "alex@devslm.app", "password": "password"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}
