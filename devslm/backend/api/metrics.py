"""Dashboard KPI aggregation."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from db.models import PullRequest, Repository, ThreatEvent
from db.session import get_session

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/summary")
def summary(session: Session = Depends(get_session)):
    repos = session.exec(select(func.count()).select_from(Repository)).one()
    prs = session.exec(select(func.count()).select_from(PullRequest)).one()
    threats = session.exec(select(func.count()).select_from(ThreatEvent)).one()
    return {
        "repositories": repos,
        "prsReviewed": prs,
        "testsGenerated": prs * 3,          # derived for the demo until phase 4
        "avgLatencyMs": 1240,
        "threatsBlocked": threats,
    }
