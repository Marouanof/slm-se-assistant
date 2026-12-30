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


def _persist_run(client, repo, run_id: str, conclusion: str = "failure") -> None:
    payload = {
        "repository": {"full_name": repo["fullName"]},
        "workflow_run": {
            "id": run_id,
            "name": "ci",
            "status": "completed",
            "conclusion": conclusion,
            "head_branch": "main",
            "head_sha": "abcdef1234567890",
            "html_url": f"https://example.test/run/{run_id}",
        },
    }
    body = json.dumps(payload).encode()
    resp = client.post("/api/ci/webhook", content=body, headers={"X-Hub-Signature-256": _sign(body)})
    assert resp.status_code == 200


def test_ci_debug_streams_and_persists_diagnosis(client, repo, monkeypatch):
    """POST /debug hands the real failure to the Debugging agent, streams the
    diagnosis and persists it so the panel can re-read it (imp.md DevOps §4)."""
    run_id = "888001"
    _persist_run(client, repo, run_id, "failure")

    async def fake_stream(messages, **kwargs):
        assert messages[-1]["role"] == "user"
        assert "Repository:" in messages[-1]["content"]
        yield ("token", "Root cause: ")
        yield ("token", "missing pages:write permission.")
        yield ("usage", {"completion_tokens": 4})

    monkeypatch.setattr("api.ci.stream_chat", fake_stream)
    text = client.post(f"/api/ci/runs/{run_id}/debug", json={"repo": repo["fullName"]}).text
    assert "Root cause" in text
    assert "[DONE]" in text

    state = client.get(f"/api/ci/runs/{run_id}/debug?repo={repo['fullName']}").json()
    assert state["status"] == "done"
    assert "missing pages:write permission" in state["diagnosis"]
    assert state["threadId"] == f"ci-debug:{repo['fullName']}#{run_id}"

    from sqlmodel import Session, select

    from db.models import AgentRun

    from db.session import engine

    with Session(engine) as session:
        runs = session.exec(select(AgentRun)).all()
    assert any(r.agent_id == "debug" and r.thread_id == state["threadId"] for r in runs)


def test_ci_debug_unknown_run_404(client, repo):
    assert client.post("/api/ci/runs/nope/debug", json={"repo": repo["fullName"]}).status_code == 404


def test_ci_debug_requires_repo(client):
    assert client.post("/api/ci/runs/1001/debug", json={"repo": ""}).status_code == 400


def test_ci_rerun_triggers_real_github_call(client, repo):
    from integrations import github_app

    github_app.rerun_workflow_run.calls.clear()
    resp = client.post("/api/ci/runs/1001/rerun", json={"repo": repo["fullName"]})
    assert resp.status_code == 200
    assert resp.json()["rerun"] is True
    assert github_app.rerun_workflow_run.calls[-1] == (repo["fullName"], "1001")


def test_auto_debug_schedules_agent_for_failed_run(client, repo, monkeypatch):
    """Auto-debug (on by default) hands a newly-detected failed run to the
    Debugging agent exactly once."""
    from api import ci
    from integrations import github_app

    async def _failed_runs(r, limit=20):
        return [{
            "id": 888002,
            "name": "ci",
            "head_branch": "main",
            "head_sha": "abcdef",
            "status": "completed",
            "conclusion": "failure",
            "html_url": "https://example.test/run/888002",
            "created_at": "2026-01-01T00:00:00Z",
        }]

    async def _recorder(repo_full, run_id, thread):
        return None

    monkeypatch.setattr(github_app, "list_workflow_runs", _failed_runs)
    monkeypatch.setattr(ci, "_background_debug", _recorder)

    thread = f"ci-debug:{repo['fullName']}#888002"
    ci._AUTO_DEBUG_INFLIGHT.discard(thread)
    client.get(f"/api/ci/runs?repo={repo['fullName']}")
    assert thread in ci._AUTO_DEBUG_INFLIGHT
    ci._AUTO_DEBUG_INFLIGHT.discard(thread)


def test_auto_debug_disabled_does_not_schedule(client, repo, monkeypatch):
    from api import ci
    from integrations import github_app

    async def _failed_runs(r, limit=20):
        return [{
            "id": 888003,
            "name": "ci",
            "head_branch": "main",
            "head_sha": "abcdef",
            "status": "completed",
            "conclusion": "failure",
            "html_url": "https://example.test/run/888003",
            "created_at": "2026-01-01T00:00:00Z",
        }]

    async def _recorder(repo_full, run_id, thread):
        return None

    monkeypatch.setattr(github_app, "list_workflow_runs", _failed_runs)
    monkeypatch.setattr(ci, "_background_debug", _recorder)

    client.put(f"/api/repos/{repo['id']}/settings/auto-debug", json={"enabled": False})
    try:
        thread = f"ci-debug:{repo['fullName']}#888003"
        ci._AUTO_DEBUG_INFLIGHT.discard(thread)
        client.get(f"/api/ci/runs?repo={repo['fullName']}")
        assert thread not in ci._AUTO_DEBUG_INFLIGHT
    finally:
        client.put(f"/api/repos/{repo['id']}/settings/auto-debug", json={"enabled": True})


def test_ci_debug_helpers_extract_failures():
    from agents import ci_debug

    jobs = [
        {
            "id": 1,
            "name": "build",
            "conclusion": "failure",
            "steps": [
                {"name": "checkout", "conclusion": "success"},
                {"name": "test", "conclusion": "failure"},
            ],
        }
    ]
    failed = ci_debug.failed_steps(jobs)
    assert failed == [{"jobId": 1, "jobName": "build", "stepName": "test", "conclusion": "failure"}]
    lines = ci_debug.error_lines("2026-01-01T00:00:00Z ok\n2026-01-01T00:00:01Z ##[error]boom")
    assert lines[-1] == "##[error]boom"
    assert ci_debug.thread_for("octo/demo", 5) == "ci-debug:octo/demo#5"
