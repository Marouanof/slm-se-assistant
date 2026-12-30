"""LLMOps registries.

Three registries give every inference/evaluation artefact a versioned identity so
runs can be reproduced and compared:

* **prompt registry** — logical prompts (``code-review.system``) with immutable,
  content-hashed versions, so a prompt edit is never a silent change.
* **dataset registry** — the corpora evaluations run against, with tasks,
  provenance and row counts.
* **evaluation registry** — an index over ``EvaluationRun`` rows grouped by
  dataset and model, the model-version comparison surface.

Everything is DB-backed and degrades honestly (empty lists) when nothing has
been registered yet.
"""

from __future__ import annotations

import hashlib
import json

from sqlmodel import Session, select

from db.models import DatasetRegistry, EvaluationRun, PromptVersion


def content_hash(text: str) -> str:
    """Stable short hash of prompt text (12 hex chars), used to version it."""
    return hashlib.sha256((text or "").encode()).hexdigest()[:12]


# --- prompt registry -------------------------------------------------------------------


def register_prompt(session: Session, name: str, content: str, *,
                    label: str = "production", notes: str = "") -> PromptVersion:
    """Register one immutable version of ``name``.

    The version number is ``max(existing) + 1`` for that name. Re-registering
    content whose hash already exists is a no-op that returns the existing row,
    so repeated startup seeding does not create duplicate versions.
    """
    digest = content_hash(content)
    existing = session.exec(
        select(PromptVersion).where(PromptVersion.name == name)
    ).all()
    for row in existing:
        if row.hash == digest:
            return row
    version = max((r.version for r in existing), default=0) + 1
    row = PromptVersion(
        name=name, version=version, hash=digest, content=content,
        label=label, notes=notes,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _prompt_public(row: PromptVersion) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "version": row.version,
        "hash": row.hash,
        "label": row.label,
        "notes": row.notes,
        "content": row.content,
        "createdAt": row.created_at.isoformat(),
    }


def list_prompts(session: Session, name: str | None = None) -> list[dict]:
    """All prompts grouped by name, newest version first."""
    query = select(PromptVersion)
    if name:
        query = query.where(PromptVersion.name == name)
    rows = session.exec(query.order_by(PromptVersion.name, PromptVersion.version.desc())).all()
    grouped: dict[str, dict] = {}
    for row in rows:
        entry = grouped.setdefault(row.name, {"name": row.name, "versions": []})
        entry["versions"].append(_prompt_public(row))
    out = list(grouped.values())
    for entry in out:
        entry["latest"] = entry["versions"][0] if entry["versions"] else None
    return sorted(out, key=lambda e: e["name"])


# --- dataset registry ------------------------------------------------------------------


def register_dataset(session: Session, name: str, *, tasks: list[str] | None = None,
                     source: str = "", rows: int | None = None, split: str = "test",
                     description: str = "") -> DatasetRegistry:
    """Upsert a dataset entry (one row per dataset name)."""
    row = session.exec(select(DatasetRegistry).where(DatasetRegistry.name == name)).first()
    if row is None:
        row = DatasetRegistry(name=name)
    if tasks is not None:
        row.tasks = json.dumps(tasks)
    if source:
        row.source = source
    if rows is not None:
        row.rows = rows
    if split:
        row.split = split
    if description:
        row.description = description
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _dataset_public(row: DatasetRegistry) -> dict:
    try:
        tasks = json.loads(row.tasks or "[]")
    except ValueError:
        tasks = []
    return {
        "id": row.id,
        "name": row.name,
        "tasks": tasks,
        "source": row.source,
        "rows": row.rows,
        "split": row.split,
        "description": row.description,
        "createdAt": row.created_at.isoformat(),
    }


def list_datasets(session: Session) -> list[dict]:
    rows = session.exec(select(DatasetRegistry).order_by(DatasetRegistry.name)).all()
    return [_dataset_public(r) for r in rows]


# --- evaluation registry ---------------------------------------------------------------


def evaluation_index(session: Session) -> dict:
    """Index EvaluationRun rows by dataset, with a per-model comparison.

    Each model's headline metric is the average of ``passAt1`` across the run's
    tasks (when present), so base-vs-SFT and quantisation arms can be lined up.
    """
    rows = session.exec(select(EvaluationRun).order_by(EvaluationRun.created_at.desc())).all()
    by_dataset: dict[str, dict] = {}
    for row in rows:
        try:
            metrics = json.loads(row.metrics or "{}")
        except ValueError:
            metrics = {}
        raw_tasks = metrics.get("tasks")
        tasks = raw_tasks if isinstance(raw_tasks, dict) else {}
        # Ablation runs store "tasks" as a list of task names; keep it for
        # display even though there is no per-task passAt1 to average there.
        task_names = list(tasks) if tasks else (raw_tasks if isinstance(raw_tasks, list) else [])
        pass_values = [
            agg["quality"]["passAt1"]
            for agg in tasks.values()
            if isinstance(agg, dict)
            and isinstance(agg.get("quality"), dict)
            and agg["quality"].get("passAt1") is not None
        ]
        entry = by_dataset.setdefault(row.dataset or "unlabelled", {"dataset": row.dataset, "runs": []})
        entry["runs"].append({
            "id": row.id,
            "model": row.model,
            "createdAt": row.created_at.isoformat(),
            "tasks": task_names,
            "passAt1": round(sum(pass_values) / len(pass_values), 4) if pass_values else None,
        })
    return {"datasets": sorted(by_dataset.values(), key=lambda e: e["dataset"]), "totalRuns": len(rows)}
