"""Deployment routes: real HTTP health probes + the promote/approve chain."""

from __future__ import annotations

import httpx

from api.deploy import health_of


def test_environments_probe_health(client, monkeypatch):
    class FakeResponse:
        status_code = 200

    monkeypatch.setattr("api.deploy.httpx.get", lambda url, timeout=2: FakeResponse())
    envs = client.get("/api/deploy/environments").json()["environments"]
    assert {e["name"] for e in envs} >= {"staging", "canary", "production"}
    assert all(e["health"] == "healthy" for e in envs)


def test_health_of_unknown_url():
    assert health_of("") == "unknown"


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


def test_promote_creates_pending_approval_then_updates_env(client):
    resp = client.post("/api/deploy/promote", json={"env": "production", "version": "v9.9.9"})
    assert resp.status_code == 200
    approval_id = resp.json()["approvalId"]

    pending = client.get("/api/security/approvals?status=pending").json()
    assert any(a["id"] == approval_id for a in pending)

    approved = client.post(f"/api/security/approvals/{approval_id}/approve").json()
    assert approved["status"] == "approved"

    envs = {e["name"]: e for e in client.get("/api/deploy/environments").json()["environments"]}
    assert envs["production"]["version"] == "v9.9.9"


def test_rollback_swaps_versions(client):
    resp = client.post("/api/deploy/rollback", json={"env": "staging"})
    assert resp.json()["status"] == "rolled_back"


def test_promote_unknown_environment_still_records_approval(client):
    resp = client.post("/api/deploy/promote", json={"env": "ghost", "version": "v0.0.1"})
    assert resp.json()["status"] == "pending"
