"""Model routes backed by the live inference gateway.

`GET /api/models` lists the real tags the gateway reports plus the latest real
evaluation run per model. Fine-tuning itself is intentionally absent: it is
handled outside this application (Google Colab). This module also hosts the
**adapter registry** — the app-side record of what the Colab runs produced, so
the served tag is reproducible (`GET/POST/DELETE /api/models/adapters`).
"""

from __future__ import annotations

import json

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from config import settings
from db.models import EvaluationRun, FineTuneAdapter
from db.session import get_session

router = APIRouter(prefix="/api/models", tags=["models"])


def _unavailable(exc: Exception) -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={"error": {"code": "INFERENCE_UNAVAILABLE", "message": str(exc)}},
    )


async def _proxy(path: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.llm_base_url}{path}")
            resp.raise_for_status()
            return resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise _unavailable(exc) from exc


async def _ready_tags() -> list[dict]:
    """Gateway tags, or an empty list when the gateway is unreachable.

    The adapter registry must stay readable even with inference offline, so this
    variant degrades to "nothing currently served" instead of raising.
    """
    try:
        return (await _proxy("/v1/models")).get("models", [])
    except HTTPException:
        return []


def _latest_evaluations(session: Session) -> dict[str, dict]:
    rows = session.exec(select(EvaluationRun).order_by(EvaluationRun.created_at.desc())).all()
    latest: dict[str, dict] = {}
    for row in rows:
        if row.model in latest:
            continue
        try:
            metrics = json.loads(row.metrics or "{}")
        except ValueError:
            metrics = {}
        latest[row.model] = {"runId": row.id, "repo": row.repo, "createdAt": row.created_at.isoformat(),
                             "metrics": metrics}
    return latest


@router.get("")
async def models(session: Session = Depends(get_session)):
    data = await _proxy("/v1/models")
    return {
        "models": data.get("models", []),
        "default": settings.default_model,
        "evaluations": _latest_evaluations(session),
        "adapters": _adapter_list(session, data.get("models", [])),
    }


@router.get("/available")
async def available():
    return await _proxy("/v1/models")


@router.get("/gpu")
async def gpu():
    return await _proxy("/v1/gpu/stats")


@router.get("/runtime")
async def runtime():
    """Live inference-gateway runtime profile (quantization, context, decoding).

    Degrades to ``available: false`` with a note when the gateway is unreachable,
    so the Monitoring screen reports "unavailable" rather than inventing a
    configuration. Every field comes straight from the gateway (``GET /v1/runtime``).
    """
    try:
        data = await _proxy("/v1/runtime")
    except HTTPException as exc:
        detail = exc.detail.get("error", {}) if isinstance(exc.detail, dict) else {}
        return {
            "available": False,
            "models": [],
            "defaultModel": settings.default_model,
            "numCtx": 0,
            "maxPredict": 0,
            "numThread": 0,
            "quantization": "unknown",
            "decoding": "unknown",
            "singleFlight": False,
            "ramGuard": False,
            "note": detail.get("message") or "inference gateway unreachable",
        }
    return {
        "available": True,
        "models": data.get("ready") or data.get("models", []),
        "defaultModel": data.get("defaultModel", settings.default_model),
        "numCtx": data.get("numCtx", 0),
        "maxPredict": data.get("maxPredict", 0),
        "numThread": data.get("numThread", 0),
        "quantization": data.get("quantization", "unknown"),
        "decoding": data.get("decoding", "unknown"),
        "singleFlight": bool(data.get("singleFlight", True)),
        "ramGuard": bool(data.get("ramGuard", True)),
    }


# --- fine-tune adapter registry ---------------------------------------------------------


def _adapter_public(row: FineTuneAdapter, ready: set[str]) -> dict:
    try:
        params = json.loads(row.params or "{}")
    except ValueError:
        params = {}
    return {
        "tag": row.tag,
        "baseModel": row.base_model,
        "method": row.method,
        "dataset": row.dataset,
        "quant": row.quant,
        "params": params,
        "notes": row.notes,
        "createdAt": row.created_at.isoformat(),
        # Whether the gateway is currently serving this tag (real readiness).
        "served": row.tag in ready,
    }


def _adapter_list(session: Session, tags: list[dict] | None = None) -> list[dict]:
    ready = {m.get("id") for m in (tags or [])}
    rows = session.exec(select(FineTuneAdapter).order_by(FineTuneAdapter.created_at.desc())).all()
    return [_adapter_public(r, ready) for r in rows]


class AdapterBody(BaseModel):
    tag: str
    baseModel: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    method: str = "qlora"
    dataset: str = ""
    quant: str = "q4_k_m"
    params: dict = {}
    notes: str = ""


@router.get("/adapters")
async def adapters(session: Session = Depends(get_session)):
    return {"adapters": _adapter_list(session, await _ready_tags())}


@router.post("/adapters")
def register_adapter(body: AdapterBody, session: Session = Depends(get_session)):
    tag = body.tag.strip()
    if not tag:
        raise HTTPException(status_code=400, detail={"error": {"code": "TAG_REQUIRED"}})
    if body.method not in ("qlora", "lora", "full"):
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_METHOD", "message": body.method}})
    row = session.exec(select(FineTuneAdapter).where(FineTuneAdapter.tag == tag)).first()
    if row is None:
        row = FineTuneAdapter(tag=tag)
    row.base_model = body.baseModel
    row.method = body.method
    row.dataset = body.dataset
    row.quant = body.quant
    row.params = json.dumps(body.params)
    row.notes = body.notes
    session.add(row)
    session.commit()
    session.refresh(row)
    return _adapter_public(row, set())


@router.delete("/adapters/{tag:path}")
def delete_adapter(tag: str, session: Session = Depends(get_session)):
    row = session.exec(select(FineTuneAdapter).where(FineTuneAdapter.tag == tag)).first()
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "ADAPTER_NOT_FOUND", "message": tag}})
    session.delete(row)
    session.commit()
    return {"deleted": tag}
