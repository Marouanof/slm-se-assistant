"""LLMOps registries: prompt versions, dataset registry, evaluation registry."""

from __future__ import annotations

import json

from sqlmodel import Session

from db.models import EvaluationRun
from db.session import engine
from llmops import registry


def test_content_hash_is_stable_and_short():
    assert registry.content_hash("abc") == registry.content_hash("abc")
    assert registry.content_hash("abc") != registry.content_hash("abcd")
    assert len(registry.content_hash("abc")) == 12


def test_prompt_registry_lists_seeded_agent_prompts(client):
    data = client.get("/api/ops/prompts").json()
    names = {p["name"] for p in data["prompts"]}
    # The six specialist agents are seeded as versioned prompts.
    assert {"code-review.system", "test-gen.system", "debug.system"} <= names
    entry = next(p for p in data["prompts"] if p["name"] == "code-review.system")
    assert entry["latest"]["version"] == 1
    assert len(entry["latest"]["hash"]) == 12


def test_register_prompt_versions_and_dedups(client):
    first = client.post(
        "/api/ops/prompts",
        json={"name": "custom.analyst", "content": "Prompt v1", "label": "production"},
    )
    assert first.status_code == 201
    assert first.json()["version"] == 1

    # Same content -> same version (dedup by hash).
    again = client.post("/api/ops/prompts", json={"name": "custom.analyst", "content": "Prompt v1"})
    assert again.json()["version"] == 1

    # Changed content -> new version.
    changed = client.post("/api/ops/prompts", json={"name": "custom.analyst", "content": "Prompt v2"})
    assert changed.json()["version"] == 2

    entry = next(
        p for p in client.get("/api/ops/prompts").json()["prompts"] if p["name"] == "custom.analyst"
    )
    assert [v["version"] for v in entry["versions"]] == [2, 1]


def test_register_prompt_validates(client):
    assert client.post("/api/ops/prompts", json={"name": "", "content": "x"}).status_code == 422
    assert client.post("/api/ops/prompts", json={"name": "x", "content": ""}).status_code == 422


def test_dataset_registry_lists_seeded_dataset(client):
    data = client.get("/api/ops/datasets").json()
    names = {d["name"] for d in data["datasets"]}
    assert "slm-benchmark-private" in names
    entry = next(d for d in data["datasets"] if d["name"] == "slm-benchmark-private")
    assert "code_generation" in entry["tasks"]


def test_register_dataset_upserts(client):
    client.post(
        "/api/ops/datasets",
        json={"name": "custom-set", "tasks": ["a"], "source": "unit", "rows": 5},
    )
    client.post(
        "/api/ops/datasets",
        json={"name": "custom-set", "tasks": ["a", "b"], "rows": 9},
    )
    entries = [d for d in client.get("/api/ops/datasets").json()["datasets"] if d["name"] == "custom-set"]
    assert len(entries) == 1  # upsert, not duplicate
    assert entries[0]["tasks"] == ["a", "b"]
    assert entries[0]["rows"] == 9


def test_evaluation_registry_indexes_runs(client):
    metrics = {
        "tasks": {
            "code_generation": {"quality": {"passAt1": 0.5}},
            "bug_detection": {"quality": {"precision": 0.8}},
        }
    }
    with Session(engine) as session:
        session.add(EvaluationRun(
            id="run-9001", model="slm-qwen3-base:q4_k_m", dataset="benchmark",
            metrics=json.dumps(metrics),
        ))
        session.commit()

    data = client.get("/api/ops/evaluations").json()
    assert data["totalRuns"] >= 1
    bench = next(d for d in data["datasets"] if d["dataset"] == "benchmark")
    run = next(r for r in bench["runs"] if r["id"] == "run-9001")
    assert run["model"] == "slm-qwen3-base:q4_k_m"
    assert run["passAt1"] == 0.5  # averaged over tasks that report passAt1
