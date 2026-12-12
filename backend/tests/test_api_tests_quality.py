"""Generated-tests routes and the quality summary / static-analysis adapters."""

from __future__ import annotations

import json


# --- tests -------------------------------------------------------------------------------


def test_coverage_starts_unmeasured(client, repo):
    data = client.get(f"/api/coverage?repo={repo['fullName']}&path=src/app.py").json()
    assert "coverage" in data
    assert data["target"] == 0.8


def test_coverage_requires_repo(client):
    assert client.get("/api/coverage").status_code == 400


def test_list_tests_requires_repo_and_path(client, repo):
    assert client.get("/api/tests").status_code == 400
    data = client.get(f"/api/tests?repo={repo['fullName']}&path=src/app.py&type=unit").json()
    assert data["tests"] == []


def test_generate_tests_calls_model(client, repo, monkeypatch):
    async def fake_complete(messages, **kwargs):
        return {
            "text": json.dumps([{
                "name": "test_add",
                "code": "from app import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            }]),
            "usage": {"prompt_tokens": 5, "completion_tokens": 5},
        }

    monkeypatch.setattr("api.tests.complete", fake_complete)
    data = client.post(
        "/api/tests/generate",
        json={"repo": repo["fullName"], "path": "src/app.py", "type": "unit"},
    ).json()
    assert data["tests"][0]["name"] == "test_add"
    assert "def test_add" in data["tests"][0]["code"]

    listed = client.get(f"/api/tests?repo={repo['fullName']}&path=src/app.py&type=unit").json()
    assert listed["tests"][0]["id"] == "unit-1"


def test_run_tests_in_sandbox_persists_coverage(client, repo, monkeypatch):
    async def fake_run(code, filename="x", queue=None, files=None, target=""):
        return {"passed": 2, "failed": 0, "coverage": 0.91, "assertions": 2,
                "runtimeMs": 100, "output": "2 passed", "sandboxed": True}

    monkeypatch.setattr("security.sandbox.run_test_file", fake_run)
    data = client.post(
        "/api/tests/run",
        json={"repo": repo["fullName"], "path": "src/app.py", "type": "unit"},
    ).json()
    assert data["passed"] == 2
    assert data["coverage"] == 0.91

    measured = client.get(f"/api/coverage?repo={repo['fullName']}&path=src/app.py").json()
    assert measured["coverage"] == 0.91


def test_commit_tests_returns_sha(client, repo):
    data = client.post(
        "/api/tests/commit",
        json={"repo": repo["fullName"], "path": "src/app.py", "type": "unit"},
    ).json()
    assert data["sha"]
    assert data["branch"].startswith("devslm/tests/")


def test_run_all_stream(client, repo, monkeypatch):
    async def fake_run(code, filename="x", queue=None, files=None, target=""):
        if queue is not None:
            queue.put_nowait("collected 2 items")
            queue.put_nowait(None)
        return {"passed": 2, "failed": 0, "coverage": 0.9, "sandboxed": True,
                "runtimeMs": 5, "output": "ok", "assertions": 2}

    monkeypatch.setattr("security.sandbox.run_test_file", fake_run)
    body = client.post(
        "/api/tests/run/stream",
        json={"repo": repo["fullName"], "path": "src/app.py", "type": "unit"},
    ).text
    assert "collected 2 items" in body
    assert "[DONE]" in body


# --- quality -----------------------------------------------------------------------------


def test_quality_summary(client, repo):
    data = client.get(f"/api/quality/summary?repo={repo['fullName']}").json()
    assert set(data) >= {"branch", "complexity", "maintainability", "coverage", "vulnCount", "issues"}


def test_quality_summary_requires_repo(client):
    assert client.get("/api/quality/summary").status_code == 400


def test_python_static_adapter_flags_dangerous_call():
    from api.quality import PythonStaticAdapter

    result = PythonStaticAdapter().run("a.py", "eval('1')\n")
    assert result["available"] is True
    assert any(i["rule"] == "dangerous-call" for i in result["issues"])


def test_secret_adapter_detects_key():
    from api.quality import SecretPatternAdapter

    result = SecretPatternAdapter().run("a.py", "KEY = 'AKIAIOSFODNN7EXAMPLE'\n")
    assert result["issues"][0]["severity"] == "critical"


def test_sonarqube_adapter_reports_unavailable():
    from api.quality import SonarQubeAdapter

    result = SonarQubeAdapter().run("a.py", "")
    assert result["available"] is False


def test_quality_scan_persists(client, repo):
    data = client.get(f"/api/quality/scan?repo={repo['fullName']}&path=config/settings.py").json()
    assert data["status"] == "completed"
    assert isinstance(data["adapters"], list)


def test_quality_adapters_endpoint(client, repo):
    data = client.get(f"/api/quality/adapters?repo={repo['fullName']}&path=config/settings.py").json()
    assert isinstance(data, list)
