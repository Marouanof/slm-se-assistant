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


def test_ci_runs_prunes_stale_rows(client, repo):
    """Runs GitHub no longer returns must not linger in the DevOps page.

    Regression: /runs upserted live runs but returned every DB row for the
    repo, so runs from a deleted/recreated repository (same name) kept
    showing after a fresh start.
    """
    from sqlmodel import Session

    from db.models import WorkflowRun
    from db.session import engine

    with Session(engine) as session:
        session.add(WorkflowRun(id="999001", repo=repo["fullName"], name="stale"))
        session.commit()

    runs = client.get(f"/api/ci/runs?repo={repo['fullName']}").json()["runs"]
    ids = [r["id"] for r in runs]
    assert "999001" not in ids
    assert "1001" in ids


def test_github_client_survives_concurrent_calls():
    """Regression: list_workflow_runs used `async with _client()`, closing the
    shared pooled client — concurrent polls (DevOps page polls every 5s) then
    failed with "Cannot open a client instance more than once" (HTTP 500)."""
    import asyncio
    import importlib

    import httpx

    from integrations import github_app

    # conftest's autouse fake replaces list_workflow_runs on the module;
    # reload to get the real implementation, then restore _client afterwards
    # (the fixture teardown re-applies the fakes for subsequent tests).
    real = importlib.reload(github_app)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"workflow_runs": [{"id": 1}]})

    shared = real._RetryClient(transport=httpx.MockTransport(handler))
    original_client = real._client
    real._client = lambda: shared  # type: ignore[assignment]
    try:
        async def go():
            return await asyncio.gather(
                *[real.list_workflow_runs(f"octo/demo{i}") for i in range(5)]
            )

        results = asyncio.run(go())
        assert all(r == [{"id": 1}] for r in results)
        assert not shared.is_closed
    finally:
        real._client = original_client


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
