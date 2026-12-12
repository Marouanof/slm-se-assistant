"""Metrics and model routes (inference gateway proxied with a stub)."""

from __future__ import annotations


def test_metrics_summary(client, repo):
    data = client.get("/api/metrics/summary").json()
    assert set(data) == {
        "repositories", "prsReviewed", "prsTracked", "testsGenerated", "avgLatencyMs", "threatsBlocked",
    }
    assert data["repositories"] >= 1


def test_models_merges_gateway_and_evaluations(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"models": [{"id": "slm-qwen3-base:q4_k_m", "ready": True, "quant": "q4_k_m", "ctx": 4096}]}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    data = client.get("/api/models").json()
    assert data["models"][0]["id"] == "slm-qwen3-base:q4_k_m"
    assert "default" in data
    assert isinstance(data["evaluations"], dict)


def test_available_models_proxy(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"models": [{"id": "slm-qwen15-sft-v3:q4_k_m"}]}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    data = client.get("/api/models/available").json()
    assert data["models"][0]["id"] == "slm-qwen15-sft-v3:q4_k_m"


def test_gpu_proxy(client, monkeypatch):
    async def fake_proxy(path, method="GET", json_body=None):
        return {"vramUsed": 19.1, "utilPct": 97}

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    assert client.get("/api/models/gpu").json()["utilPct"] == 97


def test_finetuning_routes_are_gone(client):
    assert client.get("/api/models/benchmark").status_code == 404
    assert client.get("/api/models/jobs").status_code == 404
    assert client.post("/api/models/jobs", json={"name": "x"}).status_code == 404
