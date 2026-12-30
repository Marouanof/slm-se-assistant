"""CI/CD routes backed by real GitHub Actions data.

The list endpoint syncs GitHub Actions runs into `WorkflowRun` (scoped by repo).
Pipeline steps and logs are read live from GitHub Jobs; when a repository has no
workflow runs the response is an honest empty list.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse
from sqlmodel import Session, select

from agents import ci_debug
from agents.llm_client import LLMError, complete, stream_chat
from agents.routing import task_for_agent
from api.common import github_error, repo_row
from db.models import AgentRun, ChatMessage, WorkflowRun, utcnow
from db.session import engine, get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import audit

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
    # Detect failed runs and (when auto-debug is enabled for the repo) hand the
    # failure to the Debugging Agent automatically. Idempotent per run.
    repo_record = repo_row(session, repo)
    for row in rows:
        _maybe_auto_debug(repo, row.id, row.conclusion, bool(repo_record and repo_record.auto_debug))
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


# --------------------------------------------------------------------------------------
# Automated debugging (imp.md DevOps §4)
# --------------------------------------------------------------------------------------

# Threads with a debug run currently in flight in this process, so concurrent
# `/runs` polls never launch the agent twice for the same failed run.
_AUTO_DEBUG_INFLIGHT: set[str] = set()


def _diagnosis_row(session: Session, thread: str) -> ChatMessage | None:
    return session.exec(
        select(ChatMessage)
        .where(ChatMessage.agent_id == "debug", ChatMessage.thread_id == thread, ChatMessage.role == "assistant")
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
    ).first()


def _debug_status(session: Session, thread: str) -> str:
    run = session.exec(
        select(AgentRun)
        .where(AgentRun.agent_id == "debug", AgentRun.thread_id == thread)
        .order_by(AgentRun.updated_at.desc())
    ).first()
    return run.status if run else "idle"


def _record_debug_run(thread: str, repo_id: int | None, status: str, node: str) -> int:
    with Session(engine) as session:
        row = AgentRun(agent_id="debug", thread_id=thread, repo_id=repo_id, status=status, node=node)
        session.add(row)
        session.commit()
        session.refresh(row)
        return int(row.id)


def _finish_debug_run(run_id: int, status: str, node: str) -> None:
    with Session(engine) as session:
        row = session.get(AgentRun, run_id)
        if row is None:
            return
        row.status = status
        row.node = node
        row.updated_at = utcnow()
        session.add(row)
        session.commit()


def _persist_diagnosis(thread: str, content: str, model: str) -> None:
    if not content:
        return
    with Session(engine) as session:
        session.add(ChatMessage(agent_id="debug", thread_id=thread, role="assistant", content=content, model=model))
        session.commit()


async def _failure_bundle(repo: str, run_id: str) -> dict:
    """Failing steps + error-log excerpts, gathered live from GitHub."""
    jobs = await github_app.get_run_jobs(repo, run_id)
    failed = ci_debug.failed_steps(jobs)
    logs: list[dict] = []
    for job in jobs or []:
        if job.get("conclusion") not in ci_debug.FAIL_CONCLUSIONS:
            continue
        try:
            text = await github_app.get_job_logs(repo, job.get("id"))
        except (httpx.HTTPError, GitHubNotConfigured):
            text = ""
        logs.append({"job": job.get("name", "job"), "lines": ci_debug.error_lines(text)})
    return {"failed": failed, "logs": logs}


class DebugBody(BaseModel):
    repo: str


def _debug_public(session: Session, repo: str, run_id: str) -> dict:
    thread = ci_debug.thread_for(repo, run_id)
    latest = _diagnosis_row(session, thread)
    return {
        "runId": run_id,
        "repo": repo,
        "threadId": thread,
        "status": _debug_status(session, thread),
        "diagnosis": latest.content if latest else "",
        "model": latest.model if latest else "",
        "createdAt": latest.created_at.isoformat() if latest else None,
    }


@router.get("/runs/{run_id}/debug")
def debug_state(run_id: str, repo: str = "", session: Session = Depends(get_session)):
    """Persisted diagnosis for a run (DB only), so it survives reloads."""
    repo = _require_repo(repo)
    _get(session, run_id, repo)
    return _debug_public(session, repo, run_id)


@router.post("/runs/{run_id}/debug")
async def debug_run(run_id: str, body: DebugBody, request: Request):
    """Stream the Debugging Agent's diagnosis of a failed CI run.

    The failure context (failing steps + log excerpts) is fetched from GitHub
    and handed to the real Debugging agent; the diagnosis is persisted so it can
    be re-read without re-running inference. Stop via ``POST /api/agents/debug/stop``.
    """
    repo = _require_repo(body.repo)
    with Session(engine) as session:
        run = _get(session, run_id, repo)
        repo_record = repo_row(session, repo)
        repo_id = repo_record.id if repo_record else None
        snapshot = {
            "name": run.name,
            "branch": run.branch,
            "sha": run.sha,
            "conclusion": run.conclusion,
            "status": run.status,
        }
    thread = ci_debug.thread_for(repo, run_id)
    task = task_for_agent("debug")
    running_id = _record_debug_run(thread, repo_id, "running", node="context")

    async def gen():
        parts: list[str] = []
        try:
            bundle = await _failure_bundle(repo, run_id)
            yield {"data": json.dumps({"phase": "context", "failedSteps": bundle["failed"]})}
            if await request.is_disconnected():
                _finish_debug_run(running_id, "stopped", node="disconnected")
                return
            messages = ci_debug.build_messages(
                repo,
                run_id=run_id,
                run_name=snapshot["name"],
                branch=snapshot["branch"],
                sha=snapshot["sha"],
                failed=bundle["failed"],
                logs=bundle["logs"],
            )
            usage: dict = {}
            async for kind, value in stream_chat(messages, task=task, max_tokens=1024):
                if await request.is_disconnected():
                    _finish_debug_run(running_id, "stopped", node="disconnected")
                    return
                if kind == "token":
                    parts.append(value)
                    yield {"data": json.dumps({"delta": value})}
                else:
                    usage = value
            text = "".join(parts)
            _persist_diagnosis(thread, text, task or "")
            _finish_debug_run(running_id, "done", node="done")
            if audit_logging():
                audit.log("ci_debug", "debug", "ci_debug", {"repo": repo, "run": run_id})
            yield {"data": json.dumps({"usage": usage, "model": task, "runId": run_id, "status": "done"})}
        except LLMError as exc:
            _finish_debug_run(running_id, "error", node="llm_error")
            yield {"data": json.dumps({"error": exc.as_error()})}
        except asyncio.CancelledError:
            _finish_debug_run(running_id, "stopped", node="cancelled")
            raise
        except (httpx.HTTPError, GitHubNotConfigured) as exc:
            _finish_debug_run(running_id, "error", node="github_error")
            yield {"data": json.dumps({"error": github_error(exc).detail["error"]})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.post("/runs/{run_id}/rerun")
async def rerun(run_id: str, body: DebugBody):
    """Trigger a real GitHub Actions re-run of the pipeline run."""
    repo = _require_repo(body.repo)
    try:
        await github_app.rerun_workflow_run(repo, run_id)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    audit.log("ci_rerun", "devops", "ci", {"repo": repo, "run": run_id})
    return {"rerun": True, "runId": run_id, "repo": repo}


def audit_logging() -> bool:
    from security.flags import get_flag

    return get_flag("audit_logging")


async def _background_debug(repo: str, run_id: str, thread: str) -> None:
    """Auto-debug worker: diagnose a failed run and persist the result."""
    running_id: int | None = None
    try:
        with Session(engine) as session:
            run = session.get(WorkflowRun, run_id)
            if run is None:
                return
            repo_record = repo_row(session, repo)
            repo_id = repo_record.id if repo_record else None
            snapshot = {"name": run.name, "branch": run.branch, "sha": run.sha}
        running_id = _record_debug_run(thread, repo_id, "running", node="context")
        bundle = await _failure_bundle(repo, run_id)
        messages = ci_debug.build_messages(
            repo,
            run_id=run_id,
            run_name=snapshot["name"],
            branch=snapshot["branch"],
            sha=snapshot["sha"],
            failed=bundle["failed"],
            logs=bundle["logs"],
        )
        result = await complete(messages, task=task_for_agent("debug"), max_tokens=1024)
        _persist_diagnosis(thread, result.get("text", ""), task_for_agent("debug") or "")
        _finish_debug_run(running_id, "done", node="done")
    except Exception:
        if running_id is not None:
            _finish_debug_run(running_id, "error", node="error")
    finally:
        _AUTO_DEBUG_INFLIGHT.discard(thread)


def _maybe_auto_debug(repo: str, run_id: str, conclusion: str | None, auto_debug: bool) -> None:
    """Schedule the Debugging Agent for a failed run, at most once per run."""
    if not auto_debug or conclusion != "failure":
        return
    thread = ci_debug.thread_for(repo, run_id)
    if thread in _AUTO_DEBUG_INFLIGHT:
        return
    with Session(engine) as session:
        existing = session.exec(
            select(AgentRun).where(AgentRun.agent_id == "debug", AgentRun.thread_id == thread)
        ).first()
    if existing is not None:
        return
    _AUTO_DEBUG_INFLIGHT.add(thread)
    try:
        asyncio.get_running_loop().create_task(_background_debug(repo, run_id, thread))
    except RuntimeError:
        _AUTO_DEBUG_INFLIGHT.discard(thread)
