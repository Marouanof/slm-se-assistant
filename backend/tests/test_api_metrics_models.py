"""Metrics and model-proxy routes (the mock inference server is stubbed)."""

from __future__ import annotations


def test_metrics_summary(client):
    data = client.get("/api/metrics/summary").json()
    assert set(data) == {
        "repositories", "prsReviewed", "testsGenerated", "avgLatencyMs", "threatsBlocked",
    }
    assert data["repositories"] >= 1


def test_benchmark_reads_fixture(client):
    data = client.get("/api/models/benchmark").json()
    assert "dataset" in data


def test_jobs_proxy(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"jobs": [{"id": "job-1"}]}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    assert client.get("/api/models/jobs").json()["jobs"][0]["id"] == "job-1"


def test_create_job_proxy_posts(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"id": "job-new", "method": method}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    assert client.post("/api/models/jobs", json={"name": "x"}).json()["method"] == "POST"


def test_gpu_proxy(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"vramUsed": 19.1, "utilPct": 97}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    assert client.get("/api/models/gpu").json()["utilPct"] == 97


def test_available_models_proxy(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"data": [{"id": "qwen-7b-lora"}]}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    assert client.get("/api/models/available").json()["data"]
