"""Settings GitHub connection: runtime PAT connect/disconnect (stubbed GitHub)."""

from __future__ import annotations

import pytest


@pytest.fixture
def stub_validate(monkeypatch):
    from integrations import github_app

    async def _valid(token: str):
        if token == "bad-token":
            raise github_app.GitHubTokenInvalid("401")
        return {"login": "octo-admin", "scopes": ["repo", "workflow"]}

    monkeypatch.setattr(github_app, "validate_token", _valid)


@pytest.fixture(autouse=True)
def _clean_connection(client):
    yield
    client.post("/api/settings/github/disconnect")


def test_github_status_env_fallback(client, stub_validate):
    status = client.get("/api/settings/github").json()
    assert status["connected"] is True
    assert status["source"] == "env"
    assert status["login"] == "octo-admin"
    assert "test-token" not in str(status)


def test_connect_stores_token_and_never_returns_it(client, stub_validate):
    resp = client.post(
        "/api/settings/github/connect",
        json={"token": "ghp_secretvalue1234", "webhookSecret": "whsec-demo"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connected"] is True
    assert body["source"] == "settings"
    assert body["login"] == "octo-admin"
    assert body["scopes"] == ["repo", "workflow"]
    assert body["maskedToken"] != "ghp_secretvalue1234"
    assert "secretvalue" not in str(body)
    assert body["webhookSecretConfigured"] is True

    from integrations import github_app, github_secrets
    from sqlmodel import Session

    from db.session import engine

    assert github_app.resolved_github_token() == "ghp_secretvalue1234"
    assert github_app.resolved_webhook_secret() == "whsec-demo"
    with Session(engine) as session:
        assert github_secrets.stored_github_token(session) == "ghp_secretvalue1234"


def test_connect_rejects_invalid_token(client, stub_validate):
    resp = client.post("/api/settings/github/connect", json={"token": "bad-token"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "GITHUB_TOKEN_INVALID"


def test_disconnect_clears_stored_token(client, stub_validate):
    client.post("/api/settings/github/connect", json={"token": "ghp_secretvalue1234"})
    resp = client.post("/api/settings/github/disconnect")
    assert resp.status_code == 200
    # Falls back to the env token (conftest sets GITHUB_TOKEN=test-token).
    assert resp.json()["source"] == "env"
    from integrations import github_app

    assert github_app.resolved_github_token() == "test-token"


def test_system_status_shape(client):
    body = client.get("/api/settings/system").json()
    assert "reachable" in body["inference"]
    assert body["inference"]["defaultModel"]
    assert body["github"]["source"] in {"settings", "env", "none"}
