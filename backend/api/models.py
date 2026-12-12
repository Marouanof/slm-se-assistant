"""Model routes backed by the live inference gateway.

`GET /api/models` lists the real tags the gateway reports plus the latest real
evaluation run per model. Fine-tuning is intentionally absent: it is handled
outside this application.
"""

from __future__ import annotations

import json

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from config import settings
from db.models import EvaluationRun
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
    }


@router.get("/available")
async def available():
    return await _proxy("/v1/models")


@router.get("/gpu")
async def gpu():
    return await _proxy("/v1/gpu/stats")
