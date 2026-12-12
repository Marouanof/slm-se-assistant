"""AI code review: the LLM-driven findings pipeline.

`/api/analyze/stream` is what the Code Analysis screen opens on mount. The
pipeline calls the (mock) inference server with the Code Review agent's system
prompt, parses the completion into structured findings, persists them as
`Finding` rows against the PR, and streams them one at a time so the UI shows the
AI "thinking". `POST /api/analyze` runs the same pipeline and returns the batch.
`POST /api/fixes/apply` applies a finding's patch in the sandbox and marks it
applied.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from agents import code_review
from agents.llm_client import LLMError, complete
from db.models import Finding, PullRequest, Repository
from db.session import engine, get_session
from security import audit, sandbox

router = APIRouter(prefix="/api", tags=["analyze"])

FIXTURES = Path(__file__).resolve().parent.parent / "integrations" / "fixtures"

DEFAULT_MODEL = "qwen-7b-lora"
DEFAULT_PATH = "src/api/users.py"  # fallback when the model names no file

_FENCE = re.compile(r"```[a-z0-9]*\n(.*?)```", re.DOTALL)
_LOCATION = re.compile(r"([\w./-]+\.[A-Za-z0-9]+):(\d+)")
_SEVERITY = re.compile(r"severity[:\s]+(critical|warning|info)", re.IGNORECASE)
_BARE_SEVERITY = re.compile(r"\b(critical|warning|info)\b", re.IGNORECASE)
_CATEGORY = re.compile(r"category[:\s]+(security|bug|style|perf)", re.IGNORECASE)


@lru_cache(maxsize=1)
def _fixture_files() -> dict[str, str]:
    try:
        return json.loads((FIXTURES / "files.json").read_text())
    except (OSError, ValueError):
        return {}


def _normalize_path(path: str) -> str:
    """Map `api/users.py` onto the tree's `src/api/users.py` when it exists."""
    files = _fixture_files()
    if path in files:
        return path
    for key in files:
        if key.endswith("/" + path.lstrip("./")):
            return key
    return path


def _message(text: str) -> str:
    for raw in text.splitlines():
        stripped = raw.strip()
        if _LOCATION.search(stripped):
            parts = re.split(r"\s[—–-]{1,2}\s", stripped, maxsplit=1)
            detail = parts[1] if len(parts) == 2 else stripped
            return detail.strip().rstrip(":")
    lines = text.strip().splitlines()
    return lines[0].strip() if lines else "Review finding"


def parse_findings(text: str) -> list[dict]:
    """Turn the Code Review agent's prose into structured findings."""
    blocks = [b.strip() for b in _FENCE.findall(text)]
    loc = _LOCATION.search(text)
    sev = _SEVERITY.search(text) or _BARE_SEVERITY.search(text)
    cat = _CATEGORY.search(text)
    return [
        {
            "path": _normalize_path(loc.group(1)) if loc else DEFAULT_PATH,
            "line": int(loc.group(2)) if loc else 1,
            "category": cat.group(1).lower() if cat else "security",
            "severity": sev.group(1).lower() if sev else "warning",
            "message": _message(text),
            "suggested_patch": blocks[-1] if blocks else "",
        }
    ]


def _resolve_pr(session: Session, repo: str | None, pr_number: int | None) -> PullRequest | None:
    if pr_number is None:
        return None
    stmt = select(PullRequest).where(PullRequest.number == pr_number)
    if repo:
        owner, _, name = repo.partition("/")
        repo_row = session.exec(
            select(Repository).where(Repository.owner == owner, Repository.name == name)
        ).first()
        if repo_row is not None:
            stmt = stmt.where(PullRequest.repo_id == repo_row.id)
    return session.exec(stmt).first()


def _finding_out(row: Finding) -> dict:
    return {
        "id": str(row.id),
        "path": row.path,
        "line": row.line,
        "category": row.category,
        "severity": row.severity,
        "message": row.message,
        "suggested_patch": row.suggested_patch,
    }


def _persist(
    session: Session, parsed: list[dict], repo: str | None, pr_number: int | None
) -> list[dict]:
    """Replace the PR's open findings with the freshly parsed ones."""
    pr_row = _resolve_pr(session, repo, pr_number)
    pr_id = pr_row.id if pr_row else None
    if pr_id is not None:
        for old in session.exec(
            select(Finding).where(Finding.pr_id == pr_id, Finding.status == "open")
        ).all():
            session.delete(old)
        session.flush()

    rows: list[Finding] = []
    for item in parsed:
        row = Finding(pr_id=pr_id, **item)
        session.add(row)
        rows.append(row)
    session.commit()
    for row in rows:
        session.refresh(row)
    return [_finding_out(r) for r in rows]


async def _review(
    repo: str | None, pr_number: int | None, model: str, fail: str | None = None
) -> dict:
    return await complete(
        [
            {"role": "system", "content": code_review.SYSTEM_PROMPT},
            {"role": "user", "content": f"Review the diff for repo={repo} pr={pr_number}."},
        ],
        model=model,
        fail=fail,
    )


class AnalyzeBody(BaseModel):
    repo: str | None = None
    pr: int | None = None
    model: str = DEFAULT_MODEL


class FixBody(BaseModel):
    finding_id: str
    target_file: str = ""


@router.post("/analyze")
async def analyze(body: AnalyzeBody, session: Session = Depends(get_session)):
    result = await _review(body.repo, body.pr, body.model)
    findings = _persist(session, parse_findings(result["text"]), body.repo, body.pr)
    usage = result["usage"]
    return {
        "findings": findings,
        "tokensUsed": int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0)),
        "latencyMs": int(usage.get("latency_ms", 0)),
    }


@router.get("/analyze/stream")
async def analyze_stream(
    request: Request, repo: str = "acme/backend", pr: int = 142, fail: str | None = None
):
    async def gen():
        yield {"data": json.dumps({"status": "reviewing"})}
        try:
            result = await _review(repo, pr, DEFAULT_MODEL, fail)
        except LLMError as exc:
            audit.log("llm_error", "code-review", "chat", {"code": exc.code})
            yield {"data": json.dumps({"error": exc.as_error()})}
            yield {"data": "[DONE]"}
            return
        if await request.is_disconnected():
            return
        with Session(engine) as session:
            findings = _persist(session, parse_findings(result["text"]), repo, pr)
        for finding in findings:
            if await request.is_disconnected():
                return
            yield {"data": json.dumps(finding)}
        yield {"data": json.dumps({"done": True})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.post("/fixes/apply")
async def apply_fix(body: FixBody, session: Session = Depends(get_session)):
    finding = session.get(Finding, int(body.finding_id)) if body.finding_id.isdigit() else None
    if finding is None:
        finding = session.exec(
            select(Finding).where(Finding.status == "open").order_by(Finding.id.desc())
        ).first()

    patch = finding.suggested_patch if finding else ""
    target = body.target_file or (finding.path if finding else DEFAULT_PATH)
    finding_id = finding.id if finding else None
    pr_id = finding.pr_id if finding else None

    result = await sandbox.apply_patch(target, patch)

    branch = "ai-review/pr-142"
    if finding_id is not None:
        # The `/api/analyze/stream` SSE handler may re-persist (delete then
        # re-insert) the PR's open findings while we were in the sandbox, so the
        # instance loaded above can be gone by now. Update by id in a fresh
        # transaction — a no-op if the row was already replaced, instead of a
        # StaleDataError on commit.
        with Session(engine) as fresh:
            row = fresh.get(Finding, finding_id)
            if row is not None:
                row.status = "applied"
                fresh.add(row)
                fresh.commit()
        if pr_id:
            with Session(engine) as fresh:
                pr_row = fresh.get(PullRequest, pr_id)
                if pr_row is not None:
                    branch = f"ai-review/pr-{pr_row.number}"

    audit.log("fix_applied", "code-review", "apply_patch",
              {"finding": body.finding_id, "sha": result["sha"]})
    return {"sha": result["sha"], "branch": branch, "preview": patch}
