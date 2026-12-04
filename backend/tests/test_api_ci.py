"""CI/CD routes and the GitHub webhook receiver."""

from __future__ import annotations


def test_ci_runs_are_persisted(client):
    runs = client.get("/api/ci/runs").json()["runs"]
    assert runs
    assert all("id" in r for r in runs)


def test_pipeline_detail(client):
    run_id = client.get("/api/ci/runs").json()["runs"][0]["id"]
    detail = client.get(f"/api/ci/pipelines/{run_id}").json()
    assert "run" in detail
    assert detail["steps"]


def test_pipeline_missing_run_404(client):
    assert client.get("/api/ci/pipelines/does-not-exist").status_code == 404


def test_pipeline_detail_endpoint(client):
    run_id = client.get("/api/ci/runs").json()["runs"][0]["id"]
    assert client.get(f"/api/ci/pipelines/{run_id}/detail").json()["id"] == run_id


def test_ci_logs_stream(client):
    body = client.get("/api/ci/runs/run-9021/logs?step=checkout").text
    assert "checkout" in body
    assert "[DONE]" in body


def test_webhook_persists_run(client):
    payload = {
        "workflow_run": {
            "id": "777001",
            "name": "ci",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "main",
            "head_sha": "abcdef1234567890",
            "html_url": "https://example.test/run/777001",
        }
    }
    resp = client.post("/api/ci/webhook", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["received"] is True
    assert body["verified"] is True
    assert body["run"]["id"] == "777001"
    # The run is now readable from the DB-backed endpoint.
    assert client.get("/api/ci/pipelines/777001").status_code == 200


def test_webhook_tolerates_malformed_body(client):
    resp = client.post("/api/ci/webhook", content=b"not-json-at-all")
    assert resp.status_code == 200
    assert resp.json()["received"] is True


def test_ci_step_states_for_failure(client):
    from integrations.ci_webhook import _states_for

    assert _states_for("in_progress", None)["build"] == "active"
    assert _states_for("completed", "failure")["test"] == "failed"
    assert all(v == "done" for v in _states_for("completed", "success").values())
