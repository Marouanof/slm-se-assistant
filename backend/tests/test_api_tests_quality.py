"""Generated-tests routes and the quality summary / static-analysis adapters."""

from __future__ import annotations


# --- tests -------------------------------------------------------------------------------


def test_coverage_endpoint(client):
    data = client.get("/api/coverage").json()
    assert "coverage" in data
    assert "target" in data


def test_list_tests(client):
    data = client.get("/api/tests").json()
    assert data["tests"]
    assert data["tests"][0]["id"]


def test_generate_tests_calls_model(client, monkeypatch):
    async def fake_complete(messages, **kwargs):
        return {"text": "def test_x():\n    assert True", "usage": {"prompt_tokens": 5, "completion_tokens": 5}}

    monkeypatch.setattr("api.tests.complete", fake_complete)
    data = client.post("/api/tests/generate", json={"file": "src/api/users.py", "type": "unit"}).json()
    assert data["tests"][0]["generated"]


def test_run_tests_in_sandbox_persists_coverage(client, monkeypatch):
    async def fake_run(code, filename="x", queue=None):
        return {"passed": 2, "failed": 0, "coverage": 0.91, "assertions": 2,
                "runtimeMs": 100, "output": "2 passed", "sandboxed": True}

    monkeypatch.setattr("security.sandbox.run_test_file", fake_run)
    data = client.post("/api/tests/run", json={"file": "src/api/users.py", "type": "unit"}).json()
    assert data["passed"] == 2
    assert data["coverage"] == 0.91


def test_commit_tests_returns_sha(client):
    data = client.post("/api/tests/commit", json={"file": "src/api/users.py", "type": "unit"}).json()
    assert data["sha"]
    assert data["branch"].startswith("ai-review/")


def test_run_all_stream(client, monkeypatch):
    async def fake_run(code, filename="x", queue=None):
        if queue is not None:
            queue.put_nowait("collected 2 items")
            queue.put_nowait(None)
        return {"passed": 2, "failed": 0, "coverage": 0.9, "sandboxed": True,
                "runtimeMs": 5, "output": "ok", "assertions": 2}

    monkeypatch.setattr("security.sandbox.run_test_file", fake_run)
    body = client.post("/api/tests/run/stream", json={"file": "src/api/users.py", "type": "unit"}).text
    assert "collected 2 items" in body
    assert "[DONE]" in body


# --- quality -----------------------------------------------------------------------------


def test_quality_summary(client):
    data = client.get("/api/quality/summary").json()
    assert set(data) >= {"branch", "complexity", "maintainability", "coverage", "vulnCount", "issues"}


def test_quality_adapters_when_tools_absent(monkeypatch):
    monkeypatch.setattr("api.quality.shutil.which", lambda name: None)
    from api.quality import ESLintAdapter, SonarQubeAdapter

    assert ESLintAdapter().run()["available"] is False
    assert SonarQubeAdapter().run()["available"] is False


def test_eslint_adapter_parses_report(monkeypatch):
    class FakeProc:
        stdout = (
            '[{"filePath": "a.py", "messages": '
            '[{"line": 3, "ruleId": "no-x", "message": "bad", "severity": 2}]}]'
        )

    monkeypatch.setattr("api.quality.shutil.which", lambda name: "/usr/bin/npx")
    monkeypatch.setattr("api.quality.subprocess.run", lambda *a, **k: FakeProc())
    from api.quality import ESLintAdapter

    result = ESLintAdapter().run("a.py")
    assert result["available"] is True
    assert result["issues"][0]["severity"] == "critical"
    assert result["issues"][0]["rule"] == "no-x"


def test_quality_scan_persists_and_clears(client, monkeypatch):
    monkeypatch.setattr("api.quality.shutil.which", lambda name: None)
    data = client.get("/api/quality/scan").json()
    assert data["status"] == "completed"
    assert isinstance(data["adapters"], list)


def test_quality_adapters_endpoint(client, monkeypatch):
    monkeypatch.setattr("api.quality.shutil.which", lambda name: None)
    assert isinstance(client.get("/api/quality/adapters").json(), list)
