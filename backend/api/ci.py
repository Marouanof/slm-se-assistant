"""CI/CD routes backed by real GitHub Actions data.

The list endpoint syncs GitHub Actions runs into `WorkflowRun` (scoped by repo).
Pipeline steps and logs are read live from GitHub Jobs; when a repository has no
workflow runs the response is an honest empty list.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sse_starlette.sse import EventSourceResponse
from sqlmodel import Session, select

from api.common import github_error
from db.models import WorkflowRun
from db.session import get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured

router = APIRouter(prefix="/api/ci", tags=["ci"])


def _require_repo(repo: str) -> str:
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    return repo


def _public(run: WorkflowRun) -> dict:
    return {
        "id": run.id,
        "repo": run.repo,
        "name": run.name,
        "branch": run.branch,
        "sha": run.sha,
        "status": run.status,
        "conclusion": run.conclusion,
        "url": run.url,
        "createdAt": run.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _step_state(status: str, conclusion: str | None) -> str:
    if status != "completed":
        return "active" if status == "in_progress" else "pending"
    if conclusion == "success":
        return "done"
    if conclusion in ("failure", "cancelled", "timed_out", "action_required", "skipped"):
        return "failed"
    return "done"


def _sync_run(session: Session, repo: str, item: dict) -> WorkflowRun:
    run_id = str(item.get("id"))
    row = session.get(WorkflowRun, run_id)
    if row is None:
        row = WorkflowRun(id=run_id)
    row.repo = repo
    row.name = item.get("name") or item.get("display_title") or "workflow"
    row.branch = item.get("head_branch") or ""
    row.sha = (item.get("head_sha") or "")[:12]
    row.status = item.get("status") or "completed"
    row.conclusion = item.get("conclusion")
    row.url = item.get("html_url") or ""
    created = item.get("created_at")
    if created:
        row.created_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
    else:
        row.created_at = datetime.now(timezone.utc)
    row.steps = "[]"
    session.add(row)
    return row


@router.get("/runs")
async def runs(repo: str = "", session: Session = Depends(get_session)):
    repo = _require_repo(repo)
    try:
        live = await github_app.list_workflow_runs(repo, limit=20)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    for item in live:
        _sync_run(session, repo, item)
    session.flush()
    # Prune cached runs GitHub no longer returns (deleted workflows, or a
    # deleted-and-recreated repository reusing the same name) so the DevOps
    # page never shows the previous incarnation's runs after a fresh start.
    live_ids = {str(item.get("id")) for item in live}
    for stale in session.exec(select(WorkflowRun).where(WorkflowRun.repo == repo)).all():
        if stale.id not in live_ids:
            session.delete(stale)
    session.commit()
    rows = session.exec(
        select(WorkflowRun).where(WorkflowRun.repo == repo).order_by(WorkflowRun.created_at.desc())
    ).all()
    return {"repo": repo, "runs": [_public(r) for r in rows]}


def _get(session: Session, run_id: str, repo: str) -> WorkflowRun:
    run = session.get(WorkflowRun, run_id)
    if run is None or (repo and run.repo and run.repo != repo):
        raise HTTPException(status_code=404, detail={"error": {"code": "RUN_NOT_FOUND", "message": run_id}})
    return run


@router.get("/pipelines/{run_id}")
async def pipeline(run_id: str, repo: str = "", session: Session = Depends(get_session)):
    repo = _require_repo(repo)
    run = _get(session, run_id, repo)
    try:
        jobs = await github_app.get_run_jobs(repo, run_id)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    steps: list[dict] = []
    for job in jobs:
        for step in job.get("steps", []) or []:
            steps.append(
                {
                    "name": f"{job.get('name', 'job')} / {step.get('name', 'step')}",
                    "jobId": job.get("id"),
                    "jobName": job.get("name", "job"),
                    "stepName": step.get("name", "step"),
                    "state": _step_state(step.get("status", ""), step.get("conclusion")),
                }
            )
        if not job.get("steps"):
            steps.append(
                {
                    "name": job.get("name", "job"),
                    "jobId": job.get("id"),
                    "jobName": job.get("name", "job"),
                    "stepName": job.get("name", "job"),
                    "state": _step_state(job.get("status", ""), job.get("conclusion")),
                }
            )
    return {"run": _public(run), "steps": steps}


def _match_job(jobs: list[dict], step: str) -> dict | None:
    for job in jobs:
        if step.startswith(f"{job.get('name')} / "):
            return job
        if step == job.get("name"):
            return job
    return jobs[0] if jobs else None


@router.get("/runs/{run_id}/logs")
async def logs(run_id: str, repo: str = "", step: str = "", session: Session = Depends(get_session)):
    repo = _require_repo(repo)

    async def gen():
        try:
            _get(session, run_id, repo)
            jobs = await github_app.get_run_jobs(repo, run_id)
            job = _match_job(jobs, step)
            if job is None:
                yield {"data": json.dumps({"step": step, "line": "[github] this run has no jobs"})}
                yield {"data": json.dumps({"step": step, "done": True})}
                yield {"data": "[DONE]"}
                return
            text = await github_app.get_job_logs(repo, job.get("id"))
            lines = text.splitlines() or [f"[github] no log content for job {job.get('name')}"]
            for line in lines:
                yield {"data": json.dumps({"step": step, "line": line})}
            yield {"data": json.dumps({"step": step, "done": True})}
        except HTTPException as exc:
            error = exc.detail.get("error", {"code": "RUN_NOT_FOUND"})
            yield {"data": json.dumps({"error": error})}
        except (httpx.HTTPError, GitHubNotConfigured) as exc:
            error = github_error(exc).detail["error"]
            yield {"data": json.dumps({"error": error})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.get("/pipelines/{run_id}/detail")
def pipeline_detail(run_id: str, repo: str = "", session: Session = Depends(get_session)):
    repo = _require_repo(repo)
    return _public(_get(session, run_id, repo))
