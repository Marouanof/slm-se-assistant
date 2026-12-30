"""Dashboard KPI aggregation and activity feed — every number and event is
derived from real stored state."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import not_
from sqlmodel import Session, col, func, select

from db.models import (
    AgentRun,
    DeploymentRecord,
    Finding,
    GeneratedSuite,
    LLMTrace,
    PullRequest,
    Repository,
    ReviewRun,
    ScanRun,
    Setting,
    ThreatEvent,
    Trajectory,
    WorkflowRun,
)
from db.session import get_session

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


def _to_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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


@router.get("/dashboard")
def dashboard(
    limit: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_session),
):
    """Platform-wide stats and chronological recent activity across agents,
    testing, code analysis, security, and DevOps."""

    repositories = int(session.exec(select(func.count()).select_from(Repository)).one() or 0)
    code_reviews = int(session.exec(select(func.count()).select_from(ReviewRun)).one() or 0)
    tests_generated = int(
        session.exec(select(func.coalesce(func.sum(AgentRun.tests_generated), 0))).one() or 0
    )
    test_suites = int(session.exec(select(func.count()).select_from(GeneratedSuite)).one() or 0)
    issues_detected = int(session.exec(select(func.count()).select_from(Finding)).one() or 0)
    critical_issues = int(
        session.exec(
            select(func.count()).select_from(Finding).where(Finding.severity == "critical")
        ).one()
        or 0
    )
    threats_blocked = int(session.exec(select(func.count()).select_from(ThreatEvent)).one() or 0)

    # Test execution outcomes: a suite counts as "run" once a sandbox result was
    # persisted, and "successful" when that run had no failures and no collection
    # error. Both are read back from the stored results — never a demo number.
    test_runs = 0
    successful_test_runs = 0
    for suite in session.exec(select(GeneratedSuite)).all():
        try:
            last_result = json.loads(suite.last_result or "{}")
        except ValueError:
            last_result = {}
        if isinstance(last_result, dict) and "passed" in last_result:
            test_runs += 1
            if not last_result.get("collectionError") and int(last_result.get("failed") or 0) == 0:
                successful_test_runs += 1

    avg_latency = session.exec(select(func.avg(LLMTrace.latency_ms))).one()

    # Quality overview is aggregated from persisted state only: open findings for
    # vulnerabilities/grade, measured coverage and file complexity written by the
    # scan/summary/test paths. Anything never measured stays null (never faked).
    open_findings = session.exec(select(Finding).where(Finding.status == "open")).all()
    critical_quality = sum(1 for f in open_findings if f.severity == "critical")
    warnings_quality = sum(1 for f in open_findings if f.severity == "warning")
    weighted = critical_quality * 3 + warnings_quality
    coverage_values: list[float] = []
    complexity_values: list[float] = []
    for setting in session.exec(select(Setting)).all():
        key = setting.key or ""
        if key.startswith("coverage::"):
            # Only repo-level keys (``coverage::<repo>``) aggregate platform-wide;
            # per-file keys carry a third segment and are ignored here.
            if len(key.split("::")) == 2:
                try:
                    coverage_values.append(float(setting.value))
                except ValueError:
                    pass
        elif key.startswith("complexity::"):
            try:
                complexity_values.append(float(setting.value))
            except ValueError:
                pass

    from api.quality import _maintainability

    coverage = round(sum(coverage_values) / len(coverage_values), 4) if coverage_values else None
    complexity = round(sum(complexity_values) / len(complexity_values), 1) if complexity_values else None

    repo_names = {
        r.id: f"{r.owner}/{r.name}"
        for r in session.exec(select(Repository)).all()
        if r.id is not None
    }

    items: list[tuple[datetime, dict]] = []

    def add_item(
        ts: datetime | None,
        *,
        item_id: str,
        category: str,
        title: str,
        target: str,
        detail: str,
        status: str,
        link: str,
    ) -> None:
        utc = _to_utc(ts)
        items.append(
            (
                utc,
                {
                    "id": item_id,
                    "category": category,
                    "title": title,
                    "target": target,
                    "detail": detail,
                    "status": status,
                    "link": link,
                    "timestamp": utc.isoformat(),
                },
            )
        )

    # Code analysis: completed AI review runs
    for r in session.exec(select(ReviewRun).order_by(ReviewRun.created_at.desc()).limit(limit)).all():
        target = f"{r.repo} #{r.pr_number}" if r.pr_number else (f"{r.repo} · {r.path}" if r.path else r.repo)
        if r.status == "error":
            detail = r.error or "Review failed"
        else:
            finding_label = "1 finding" if r.findings == 1 else f"{r.findings} findings"
            detail = f"{finding_label} ({r.critical} critical)" if r.critical > 0 else finding_label
        add_item(
            r.created_at,
            item_id=f"review-{r.id}",
            category="code_analysis",
            title=f"Code review · PR #{r.pr_number}" if r.pr_number else "Code review",
            target=target,
            detail=detail,
            status=r.status,
            link="/code",
        )

    # Quality & security scans
    for s in session.exec(select(ScanRun).order_by(ScanRun.created_at.desc()).limit(limit)).all():
        is_security = s.kind == "security"
        finding_label = "1 finding" if s.findings == 1 else f"{s.findings} findings"
        detail = f"{s.files_scanned} files · {finding_label}"
        target = f"{s.repo} · {s.path}" if s.path else s.repo
        add_item(
            s.created_at,
            item_id=f"scan-{s.id}",
            category="security" if is_security else "code_analysis",
            title="Security scan" if is_security else "Quality scan",
            target=target,
            detail=detail,
            status="warning" if s.critical > 0 else "done",
            link="/security" if is_security else "/code",
        )

    # Agents: multi-agent workflow trajectories (1 row per workflow)
    for t in session.exec(select(Trajectory).order_by(Trajectory.updated_at.desc()).limit(limit)).all():
        target = f"{t.repo} #{t.pr_number}" if t.pr_number else t.repo
        detail = f"{t.iterations} fix iter · {t.tokens} tok" if t.tokens else f"{t.iterations} fix iter"
        if t.stopped_reason:
            detail = f"{detail} · {t.stopped_reason}"
        add_item(
            t.updated_at or t.created_at,
            item_id=f"traj-{t.id}",
            category="agents",
            title="Agent workflow",
            target=target or t.thread_id,
            detail=detail,
            status=t.status,
            link="/agents",
        )

    # Agents: individual chat runs (exclude workflow node fan-out and test generation runs)
    agent_runs = session.exec(
        select(AgentRun)
        .where(not_(col(AgentRun.thread_id).startswith("workflow:")), AgentRun.node != "generate")
        .order_by(col(AgentRun.updated_at).desc())
        .limit(limit)
    ).all()
    for a in agent_runs:
        repo_label = repo_names.get(a.repo_id, "") if a.repo_id is not None else ""
        target = f"{repo_label} #{a.pr_number}" if (repo_label and a.pr_number) else (repo_label or a.thread_id)
        detail = f"node: {a.node}" if a.node and a.node != "done" else "chat session"
        add_item(
            a.updated_at or a.created_at,
            item_id=f"agent-{a.id}",
            category="agents",
            title=f"Agent · {a.agent_id}",
            target=target,
            detail=detail,
            status=a.status,
            link="/agents",
        )

    # Testing: generated suites and their latest sandbox result
    for suite in session.exec(
        select(GeneratedSuite).order_by(GeneratedSuite.updated_at.desc()).limit(limit)
    ).all():
        try:
            tests = json.loads(suite.tests or "[]")
        except ValueError:
            tests = []
        try:
            last_result = json.loads(suite.last_result or "{}")
        except ValueError:
            last_result = {}
        count = len(tests) if isinstance(tests, list) else 0
        if isinstance(last_result, dict) and "passed" in last_result:
            passed = int(last_result.get("passed") or 0)
            failed = int(last_result.get("failed") or 0)
            collection_err = bool(last_result.get("collectionError"))
            if collection_err:
                status = "error"
                detail = "Collection error"
            elif failed > 0:
                status = "failed"
                detail = f"{passed} passed · {failed} failed"
            else:
                status = "passed"
                detail = f"{passed} passed"
        else:
            status = "done"
            detail = f"{count} test generated" if count == 1 else f"{count} tests generated"
        add_item(
            suite.updated_at or suite.created_at,
            item_id=f"suite-{suite.id}",
            category="testing",
            title=f"{suite.type.capitalize()} tests",
            target=f"{suite.repo} · {suite.path}",
            detail=detail,
            status=status,
            link="/tests",
        )

    # Security: threat events
    for th in session.exec(
        select(ThreatEvent).order_by(ThreatEvent.created_at.desc()).limit(limit)
    ).all():
        status = "blocked" if "blocked" in (th.category or "") else (th.severity or "warning")
        add_item(
            th.created_at,
            item_id=f"threat-{th.id}",
            category="security",
            title=th.category.replace("_", " ").capitalize(),
            target=th.agent_id or "guardrails",
            detail=th.detail or th.detector,
            status=status,
            link="/security",
        )

    # DevOps: CI pipeline runs
    for w in session.exec(
        select(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(limit)
    ).all():
        status = w.conclusion or w.status or "completed"
        sha = w.sha[:7] if w.sha else ""
        detail = f"branch {w.branch} · {sha}" if sha else f"branch {w.branch}"
        add_item(
            w.created_at,
            item_id=f"ci-{w.id}",
            category="devops",
            title=f"CI · {w.name}",
            target=w.repo or w.branch,
            detail=detail,
            status=status,
            link="/devops",
        )

    # DevOps: deployments & rollbacks
    for d in session.exec(
        select(DeploymentRecord).order_by(DeploymentRecord.created_at.desc()).limit(limit)
    ).all():
        detail = f"{d.version or d.ref}".strip() or d.detail
        add_item(
            d.created_at,
            item_id=f"deploy-{d.id}",
            category="devops",
            title=f"{d.action.capitalize()} → {d.environment}",
            target=d.repo,
            detail=detail,
            status=d.status,
            link="/devops",
        )

    items.sort(key=lambda pair: pair[0], reverse=True)
    recent_activity = [entry for _, entry in items[:limit]]

    return {
        "stats": {
            "codeReviews": code_reviews,
            "testsGenerated": tests_generated,
            "testSuites": test_suites,
            "testRuns": test_runs,
            "successfulTestRuns": successful_test_runs,
            "issuesDetected": issues_detected,
            "criticalIssues": critical_issues,
            "repositories": repositories,
            "threatsBlocked": threats_blocked,
            "avgLatencyMs": int(round(avg_latency)) if avg_latency else 0,
        },
        "quality": {
            "coverage": coverage,
            "coverageMeasured": coverage is not None,
            "vulnerabilities": critical_quality,
            "issues": len(open_findings),
            "complexity": complexity,
            "complexityMeasured": complexity is not None,
            "maintainability": _maintainability(weighted),
        },
        "recentActivity": recent_activity,
    }
