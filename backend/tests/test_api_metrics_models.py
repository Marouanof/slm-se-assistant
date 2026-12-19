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


def test_models_runtime_proxies_gateway(client, monkeypatch):
    async def fake_proxy(path):
        assert path == "/v1/runtime"
        return {
            "models": ["slm-qwen3-base:q4_k_m"],
            "ready": ["slm-qwen3-base:q4_k_m"],
            "defaultModel": "slm-qwen3-base:q4_k_m",
            "numCtx": 8192,
            "maxPredict": 2048,
            "numThread": 2,
            "quantization": "Q4_K_M",
            "decoding": "greedy (temp=0, top_k=1, seed=42)",
            "singleFlight": True,
            "ramGuard": True,
        }

    monkeypatch.setattr("api.models._proxy", fake_proxy)
    data = client.get("/api/models/runtime").json()
    assert data["available"] is True
    assert data["numCtx"] == 8192
    assert data["quantization"] == "Q4_K_M"
    assert data["singleFlight"] is True


def test_models_runtime_degrades_when_gateway_down(client, monkeypatch):
    from fastapi import HTTPException

    async def boom(path):
        raise HTTPException(503, detail={"error": {"code": "INFERENCE_UNAVAILABLE", "message": "down"}})

    monkeypatch.setattr("api.models._proxy", boom)
    data = client.get("/api/models/runtime").json()
    # Honest unavailability: never invent a configuration.
    assert data["available"] is False
    assert data["note"]
    assert data["models"] == []


def test_finetuning_routes_are_gone(client):
    assert client.get("/api/models/benchmark").status_code == 404
    assert client.get("/api/models/jobs").status_code == 404
    assert client.post("/api/models/jobs", json={"name": "x"}).status_code == 404


def test_adapter_registry_lists_seeded_adapter(client):
    data = client.get("/api/models/adapters").json()
    tags = {a["tag"] for a in data["adapters"]}
    assert "slm-qwen15-sft-v3:q4_k_m" in tags
    row = next(a for a in data["adapters"] if a["tag"] == "slm-qwen15-sft-v3:q4_k_m")
    assert row["method"] == "qlora"
    assert row["params"]["r"] == 16


def test_adapter_register_and_delete(client):
    tag = "slm-qwen3-sft-v9:q4_k_m"
    resp = client.post("/api/models/adapters", json={
        "tag": tag, "method": "qlora", "quant": "q4_k_m", "dataset": "my-data",
        "params": {"r": 8, "epochs": 2},
    })
    assert resp.status_code == 200
    assert resp.json()["tag"] == tag
    assert client.get("/api/models/adapters").json()["adapters"][0]["tag"] == tag

    assert client.delete(f"/api/models/adapters/{tag}").json()["deleted"] == tag
    tags = {a["tag"] for a in client.get("/api/models/adapters").json()["adapters"]}
    assert tag not in tags


def test_adapter_register_validates_method(client):
    resp = client.post("/api/models/adapters", json={"tag": "x:q4", "method": "quantum"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"]["code"] == "BAD_METHOD"
