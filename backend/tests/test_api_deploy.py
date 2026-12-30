"""Deployment routes: real health probes + the promote/approve chain."""

from __future__ import annotations

import httpx
from sqlmodel import Session, select

from api.deploy import health_of
from db.models import Environment
from db.session import engine


def test_environments_are_configuration_rows(client):
    # The environment health URL is configuration, not a code constant: a host
    # `.env` may point at a real URL whose probe raises ConnectError. Blank the
    # stored URLs so the test asserts the row/health contract, not the host config.
    with Session(engine) as session:
        for row in session.exec(select(Environment)).all():
            row.url = ""
            session.add(row)
        session.commit()

    envs = client.get("/api/deploy/environments").json()["environments"]
    assert {e["name"] for e in envs} >= {"staging", "canary", "production"}
    # No configured URL -> health is honestly "unknown", never fabricated.
    assert all(e["health"] == "unknown" for e in envs)


def test_health_of_unknown_url():
    assert health_of("") == "unknown"


def test_health_of_healthy(monkeypatch):
    class FakeResponse:
        status_code = 200

    monkeypatch.setattr("api.deploy.httpx.get", lambda url, timeout=2: FakeResponse())
    assert health_of("http://x") == "healthy"


def test_health_of_unreachable(monkeypatch):
    def boom(url, timeout=2):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr("api.deploy.httpx.get", boom)
    assert health_of("http://nope.local") == "unreachable"


def test_health_of_degraded(monkeypatch):
    class FakeResponse:
        status_code = 503

    monkeypatch.setattr("api.deploy.httpx.get", lambda url, timeout=2: FakeResponse())
    assert health_of("http://x") == "degraded"


def test_promote_creates_pending_approval_then_deploys(client, repo):
    resp = client.post(
        "/api/deploy/promote",
        json={"env": "production", "repo": repo["fullName"], "version": "v9.9.9"},
    )
    assert resp.status_code == 200
    approval_id = resp.json()["approvalId"]
    assert resp.json()["status"] == "pending"

    pending = client.get("/api/security/approvals?status=pending").json()
    assert any(a["id"] == approval_id for a in pending)

    approved = client.post(f"/api/security/approvals/{approval_id}/approve").json()
    assert approved["status"] == "approved"
    assert approved["deployment"]["status"] == "deployed"
    assert approved["deployment"]["deploymentId"] == 42

    envs = {e["name"]: e for e in client.get("/api/deploy/environments").json()["environments"]}
    assert envs["production"]["version"] == "v9.9.9"


def test_rollback_creates_pending_approval(client, repo):
    resp = client.post("/api/deploy/rollback", json={"env": "staging", "repo": repo["fullName"]})
    assert resp.json()["status"] == "pending"
    assert resp.json()["approvalId"]


def test_denied_promotion_does_not_deploy(client, repo):
    created = client.post(
        "/api/deploy/promote",
        json={"env": "canary", "repo": repo["fullName"], "version": "v0.0.1"},
    ).json()
    denied = client.post(f"/api/security/approvals/{created['approvalId']}/deny").json()
    assert denied["status"] == "denied"
    assert denied["deployment"] is None


def test_promote_unknown_environment_still_records_approval(client, repo):
    resp = client.post(
        "/api/deploy/promote",
        json={"env": "ghost", "repo": repo["fullName"], "version": "v0.0.1"},
    )
    assert resp.json()["status"] == "pending"


def test_promote_requires_repo(client):
    # `repo` is a required field; an explicit empty value is rejected by the route.
    assert client.post("/api/deploy/promote", json={"env": "production", "repo": ""}).status_code == 400


def test_approved_promotion_is_recorded_in_history(client, repo):
    created = client.post(
        "/api/deploy/promote",
        json={"env": "production", "repo": repo["fullName"], "version": "v1.2.3"},
    ).json()
    approved = client.post(f"/api/security/approvals/{created['approvalId']}/approve").json()
    assert approved["deployment"]["status"] == "deployed"

    history = client.get(f"/api/deploy/history?repo={repo['fullName']}").json()
    assert history
    top = history[0]
    assert top["env"] == "production"
    assert top["action"] == "promote"
    assert top["status"] == "deployed"
    assert top["version"] == "v1.2.3"
    assert top["repo"] == repo["fullName"]


def test_denied_promotion_writes_no_history(client, repo):
    created = client.post(
        "/api/deploy/promote",
        json={"env": "canary", "repo": repo["fullName"], "version": "v0.0.9"},
    ).json()
    client.post(f"/api/security/approvals/{created['approvalId']}/deny")
    history = client.get(f"/api/deploy/history?repo={repo['fullName']}").json()
    assert all(h["version"] != "v0.0.9" for h in history)
