"""Dashboard KPI aggregation — every number comes from the database."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from db.models import AgentRun, LLMTrace, PullRequest, Repository, ThreatEvent
from db.session import get_session

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/summary")
def summary(session: Session = Depends(get_session)):
    repositories = session.exec(select(func.count()).select_from(Repository)).one()
    prs_reviewed = session.exec(select(func.count()).select_from(PullRequest)).one()
    threats = session.exec(select(func.count()).select_from(ThreatEvent)).one()

    tests_generated = session.exec(
        select(func.coalesce(func.sum(AgentRun.tests_generated), 0))
    ).one()
    avg_latency = session.exec(select(func.avg(LLMTrace.latency_ms))).one()

    return {
        "repositories": int(repositories or 0),
        "prsReviewed": int(prs_reviewed or 0),
        "testsGenerated": int(tests_generated or 0),
        "avgLatencyMs": int(round(avg_latency)) if avg_latency else 0,
        "threatsBlocked": int(threats or 0),
    }
