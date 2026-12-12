"""CI/CD routes backed by GitHub Actions and the signed webhook receiver."""

from __future__ import annotations

import hashlib
import hmac
import json

from config import settings


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(settings.github_webhook_secret.encode(), body, hashlib.sha256).hexdigest()


def test_ci_runs_sync_from_github(client, repo):
    runs = client.get(f"/api/ci/runs?repo={repo['fullName']}").json()["runs"]
    assert runs and runs[0]["id"] == "1001"


def test_ci_runs_requires_repo(client):
    assert client.get("/api/ci/runs").status_code == 400


def test_pipeline_detail(client, repo):
    run_id = client.get(f"/api/ci/runs?repo={repo['fullName']}").json()["runs"][0]["id"]
    detail = client.get(f"/api/ci/pipelines/{run_id}?repo={repo['fullName']}").json()
    assert "run" in detail
    assert detail["steps"]


def test_pipeline_missing_run_404(client, repo):
    assert client.get(f"/api/ci/pipelines/does-not-exist?repo={repo['fullName']}").status_code == 404


def test_pipeline_detail_endpoint(client, repo):
    run_id = client.get(f"/api/ci/runs?repo={repo['fullName']}").json()["runs"][0]["id"]
    body = client.get(f"/api/ci/pipelines/{run_id}/detail?repo={repo['fullName']}").json()
    assert body["id"] == run_id


def test_ci_logs_stream(client, repo):
    body = client.get(f"/api/ci/runs/1001/logs?repo={repo['fullName']}&step=build / checkout").text
    assert "checkout" in body
    assert "[DONE]" in body


def test_webhook_persists_signed_run(client):
    payload = {
        "repository": {"full_name": "octo/demo"},
        "workflow_run": {
            "id": 777001,
            "name": "ci",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "main",
            "head_sha": "abcdef1234567890",
            "html_url": "https://example.test/run/777001",
        },
    }
    body = json.dumps(payload).encode()
    resp = client.post(
        "/api/ci/webhook",
        content=body,
        headers={"X-Hub-Signature-256": _sign(body)},
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["received"] is True
    assert result["verified"] is True
    assert result["run"]["id"] == "777001"
    assert client.get("/api/ci/pipelines/777001?repo=octo/demo").status_code == 200


def test_webhook_rejects_bad_signature(client):
    resp = client.post(
        "/api/ci/webhook",
        content=b"{}",
        headers={"X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert resp.status_code == 401


def test_webhook_tolerates_malformed_json(client):
    body = b"not-json-at-all"
    resp = client.post(
        "/api/ci/webhook",
        content=body,
        headers={"X-Hub-Signature-256": _sign(body)},
    )
    assert resp.status_code == 200
    assert resp.json()["received"] is True


def test_ci_step_states():
    from api.ci import _step_state

    assert _step_state("in_progress", None) == "active"
    assert _step_state("completed", "failure") == "failed"
    assert _step_state("completed", "success") == "done"
    assert _step_state("queued", None) == "pending"
