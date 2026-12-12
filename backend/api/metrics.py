"""Dashboard KPI aggregation — every number is derived from real stored state."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from db.models import AgentRun, Finding, LLMTrace, PullRequest, Repository, ThreatEvent
from db.session import get_session

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/summary")
def summary(session: Session = Depends(get_session)):
    repositories = session.exec(select(func.count()).select_from(Repository)).one()
    reviewed = session.exec(
        select(func.count(func.distinct(Finding.pr_id))).where(Finding.pr_id.is_not(None))
    ).one()
    threats = session.exec(select(func.count()).select_from(ThreatEvent)).one()
    tests_generated = session.exec(
        select(func.coalesce(func.sum(AgentRun.tests_generated), 0))
    ).one()
    avg_latency = session.exec(select(func.avg(LLMTrace.latency_ms))).one()

    return {
        "repositories": int(repositories or 0),
        "prsReviewed": int(reviewed or 0),
        "prsTracked": int(session.exec(select(func.count()).select_from(PullRequest)).one() or 0),
        "testsGenerated": int(tests_generated or 0),
        "avgLatencyMs": int(round(avg_latency)) if avg_latency else 0,
        "threatsBlocked": int(threats or 0),
    }
