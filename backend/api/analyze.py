"""AI code review over real repository data.

The pipeline fetches a real GitHub pull-request diff (or a real file at a ref),
sends it to the configured Ollama model through the inference gateway, parses a
strict JSON finding array, persists the findings, and streams them. Applying a
finding posts a real GitHub PR review comment — it never pretends to write a
branch that does not exist.
"""

from __future__ import annotations

import json
import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from agents import code_review
from agents.llm_client import LLMError, complete
from api.common import github_error, repo_identity, severity_counts
from config import settings
from db.models import Finding, PullRequest, Repository, ReviewRun
from db.session import engine, get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import audit, input_filter
from security.flags import get_flag

router = APIRouter(prefix="/api", tags=["analyze"])

REVIEW_CATEGORIES = {"security", "bug", "style", "perf"}
SEVERITIES = {"info", "warning", "critical"}
MAX_CONTEXT_CHARS = 60_000

_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)
_LOCATION = re.compile(r"([\w./-]+\.[A-Za-z0-9]+):(\d+)")
_SEVERITY = re.compile(r"severity[:\s]+(critical|warning|info)", re.IGNORECASE)
_CATEGORY = re.compile(r"category[:\s]+(security|bug|style|perf)", re.IGNORECASE)

_JSON_INSTRUCTION = (
    "Return only a JSON array (no prose, no markdown fences). Each element must be "
    '{"path": "<repo-relative file path>", "line": <integer>, "category": '
    '"security|bug|style|perf", "severity": "info|warning|critical", '
    '"message": "<one sentence>", "suggested_patch": "<replacement code or empty>"}. '
    "Only reference files present in the supplied diff or file. Return [] when there "
    "are no real findings."
)


def _diff_paths(diff: str) -> set[str]:
    paths: set[str] = set()
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            paths.add(line[6:].strip())
        elif line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) >= 4 and parts[3].startswith("b/"):
                paths.add(parts[3][2:])
    return paths


def _normalize_path(candidate: str, allowed: set[str], default: str) -> str:
    cleaned = candidate.lstrip("./") if candidate else ""
    if cleaned in allowed:
        return cleaned
    for path in allowed:
        if path.endswith("/" + cleaned):
            return path
    return default


_INVALID_ESCAPE = re.compile(r"\\(?![\"\\/bfnrtu])")


def _repair_escapes(text: str) -> str:
    """Double-escape invalid JSON escapes (\w, \s, \d…) the model emits when
    quoting Python regexes inside JSON strings, so the value round-trips."""
    return _INVALID_ESCAPE.sub(r"\\\\", text)


def _balanced_objects(text: str) -> list[str]:
    """Every balanced ``{...}`` substring (string-aware), in order."""
    out: list[str] = []
    depth = 0
    start = -1
    in_str = False
    escaped = False
    for i, ch in enumerate(text):
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start >= 0:
                out.append(text[start : i + 1])
                start = -1
    return out


def _extract_json(text: str) -> list[dict] | None:
    candidate = text.strip()
    fenced = _JSON_FENCE.search(candidate)
    if fenced:
        candidate = fenced.group(1).strip()
    start = candidate.find("[")
    end = candidate.rfind("]")
    if start >= 0 and end > start:
        blob = candidate[start : end + 1]
        for attempt in (blob, _repair_escapes(blob)):
            try:
                parsed = json.loads(attempt)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                parsed = parsed.get("findings", [])
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
    # Salvage per-object: a fenced array whose items contain unescaped
    # backslashes (Python regexes quoted in messages) is invalid JSON as a
    # whole, but each object parses once its escapes are repaired.
    items: list[dict] = []
    for obj in _balanced_objects(candidate):
        for attempt in (obj, _repair_escapes(obj)):
            try:
                parsed = json.loads(attempt)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                items.append(parsed)
            break
    return items or None


def _from_dicts(items: list[dict], allowed: set[str], default_path: str) -> list[dict]:
    default = default_path or (next(iter(allowed), ""))
    out: list[dict] = []
    for item in items:
        if not default:
            continue
        path = _normalize_path(str(item.get("path", "")), allowed, default)
        try:
            line = max(1, int(item.get("line", 1)))
        except (TypeError, ValueError):
            line = 1
        severity = str(item.get("severity", "warning")).lower()
        category = str(item.get("category", "bug")).lower()
        message = str(item.get("message") or "").strip()
        if not message:
            continue
        out.append(
            {
                "path": path,
                "line": line,
                "category": category if category in REVIEW_CATEGORIES else "bug",
                "severity": severity if severity in SEVERITIES else "warning",
                "message": message,
                "suggested_patch": str(item.get("suggested_patch") or ""),
            }
        )
    # Small models often loop, re-emitting the same finding at shifted line
    # numbers; collapse exact repeats (keep the first) and cap the count.
    seen: set[tuple[str, str, str, str]] = set()
    deduped: list[dict] = []
    for item in out:
        key = (item["path"], item["category"], item["severity"], item["message"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped[:20]


def _from_prose(text: str, allowed: set[str], default_path: str) -> list[dict]:
    """Last-resort parse: one finding from prose, attributed only to a real path."""
    if not allowed and not default_path:
        return []
    loc = _LOCATION.search(text)
    path = _normalize_path(loc.group(1) if loc else "", allowed, default_path)
    if not path:
        return []
    sev = _SEVERITY.search(text)
    cat = _CATEGORY.search(text)

    def _meaningful(line: str) -> str:
        line = line.strip()
        # Drop markdown fences (including the language tag, e.g. ```json)
        # and list numbering so a fence line never becomes the message.
        if line.startswith("```"):
            return ""
        line = re.sub(r"^\d+[.)]\s*", "", line)
        return line

    message = next(
        (ln for ln in (_meaningful(raw) for raw in text.splitlines()) if ln and ln not in ("[", "]", "{", "}")),
        "",
    )
    if not message:
        return []
    fenced = _JSON_FENCE.search(text)
    return [
        {
            "path": path,
            "line": int(loc.group(2)) if loc else 1,
            "category": cat.group(1).lower() if cat else "bug",
            "severity": sev.group(1).lower() if sev else "warning",
            "message": message[:500],
            "suggested_patch": fenced.group(1).strip() if fenced else "",
        }
    ]


def parse_findings(
    text: str,
    allowed_paths: set[str] | None = None,
    default_path: str = "",
) -> list[dict]:
    """Parse a model completion into structured findings without inventing paths."""
    allowed = set(allowed_paths or set())
    if default_path:
        allowed.add(default_path)
    structured = _extract_json(text)
    if structured is not None:
        return _from_dicts(structured, allowed, default_path)
    return _from_prose(text, allowed, default_path)


class ReviewContext(BaseModel):
    repo: str
    pr: int | None = None
    file: str | None = None
    ref: str | None = None
    model: str = settings.default_model


def _guard(content: str, source: str) -> str:
    """Redact inbound secrets and flag indirect injection in untrusted review content.

    Diffs, PR bodies and file contents are data, never instructions: the input
    filter runs over them and any hits are written to the live threat feed before
    the content is placed into the review prompt. No-op when the safeguard is off.
    """
    if not get_flag("input_validation"):
        return content
    cleaned, threats, secrets = input_filter.sanitize_untrusted(content, source=source)
    for hit in secrets:
        audit.record_threat(
            "input_secret_scrubbed", "critical", hit.get("type", ""),
            f"Secret redacted from {source} before review",
            raw_input=hit.get("snippet", ""), agent_id="code-review",
        )
    for threat in threats:
        audit.record_threat(
            "indirect_injection", threat.get("severity", "warning"), threat.get("detector", ""),
            f"Suspicious instruction in {source}",
            raw_input=threat.get("snippet", ""), agent_id="code-review",
        )
    return cleaned



async def _load_context(body: ReviewContext) -> tuple[str, set[str], str]:
    """Fetch the real diff/file; return (prompt context, allowed paths, default path)."""
    if body.pr is not None:
        diff = await github_app.get_pull_diff(body.repo, body.pr)
        if not diff.strip():
            raise HTTPException(
                status_code=422,
                detail={"error": {"code": "EMPTY_DIFF", "message": f"PR #{body.pr} has no diff"}},
            )
        diff = _guard(diff[:MAX_CONTEXT_CHARS], f"pull:{body.repo}#{body.pr}")
        paths = _diff_paths(diff)
        default = next(iter(paths), "")
        return (
            f"Repository: {body.repo}\nPull request: #{body.pr}\n\nUnified diff:\n"
            f"{diff}",
            paths,
            default,
        )
    if body.file:
        content = await github_app.get_file(body.repo, body.file, ref=body.ref)
        if content is None:
            raise HTTPException(
                status_code=404,
                detail={"error": {"code": "FILE_NOT_FOUND", "message": body.file}},
            )
        content = _guard(content[:MAX_CONTEXT_CHARS], f"file:{body.repo}/{body.file}")
        return (
            f"Repository: {body.repo}\nFile: {body.file}\nRef: {body.ref or '(default branch)'}\n\nFile content:\n"
            f"{content}",
            {body.file},
            body.file,
        )
    raise HTTPException(
        status_code=400,
        detail={"error": {"code": "REVIEW_TARGET_REQUIRED", "message": "pass pr or file"}},
    )


async def _review(body: ReviewContext, fail: str | None = None) -> tuple[dict, set[str], str]:
    context, allowed, default_path = await _load_context(body)
    # NOTE: code_review.SYSTEM_PROMPT asks for a numbered list; sending it
    # together with the JSON-only instruction below produced prose replies
    # the JSON parser could not read (degrading into fence-junk findings).
    # This endpoint's contract is structured JSON, so it uses a format-free
    # system prompt and a bounded, low-temperature completion.
    result = await complete(
        [
            {
                "role": "system",
                "content": (
                    "You are the DevSLM Code Review agent. Review the provided file or "
                    "diff for security issues, bugs, style problems and performance "
                    "problems. Be terse and specific.\n\n" + _JSON_INSTRUCTION
                ),
            },
            {"role": "user", "content": context},
        ],
        model=body.model,
        temperature=0.1,
        max_tokens=1024,
        fail=fail,
    )
    return result, allowed, default_path


def _finding_out(row: Finding) -> dict:
    return {
        "id": str(row.id),
        "repo": row.repo,
        "path": row.path,
        "line": row.line,
        "category": row.category,
        "severity": row.severity,
        "message": row.message,
        "suggested_patch": row.suggested_patch,
        "status": row.status,
    }


def _pr_row(session: Session, repo: str, pr_number: int | None) -> PullRequest | None:
    if pr_number is None:
        return None
    owner, _, name = repo.partition("/")
    repo_row = session.exec(
        select(Repository).where(Repository.owner == owner, Repository.name == name)
    ).first()
    if repo_row is None:
        return None
    return session.exec(
        select(PullRequest).where(
            PullRequest.repo_id == repo_row.id, PullRequest.number == pr_number
        )
    ).first()


def _persist(
    session: Session,
    parsed: list[dict],
    repo: str,
    pr_number: int | None,
    default_path: str,
) -> list[dict]:
    pr_row = _pr_row(session, repo, pr_number)
    pr_id = pr_row.id if pr_row else None

    existing = session.exec(select(Finding).where(Finding.repo == repo)).all()
    for old in existing:
        if old.category not in REVIEW_CATEGORIES:
            continue
        if pr_id is not None and old.pr_id != pr_id:
            continue
        if pr_id is None and default_path and old.path != default_path:
            continue
        if old.status == "applied":
            continue
        session.delete(old)
    session.flush()

    rows: list[Finding] = []
    for item in parsed:
        row = Finding(pr_id=pr_id, repo=repo, **item)
        session.add(row)
        rows.append(row)
    session.commit()
    for row in rows:
        session.refresh(row)
    return [_finding_out(r) for r in rows]


def _review_out(row: ReviewRun) -> dict:
    return {
        "id": row.id,
        "repo": row.repo,
        "pr": row.pr_number,
        "path": row.path,
        "ref": row.ref,
        "model": row.model,
        "status": row.status,
        "findings": row.findings,
        "critical": row.critical,
        "warning": row.warning,
        "info": row.info,
        "tokensUsed": row.tokens_used,
        "durationMs": row.duration_ms,
        "error": row.error,
        "createdAt": row.created_at.isoformat(),
    }


def _record_review(
    session: Session,
    repo: str,
    pr_number: int | None,
    path: str,
    ref: str,
    model: str,
    findings: list[dict],
    tokens_used: int,
    duration_ms: int,
) -> ReviewRun:
    """Persist a completed review so it can be revisited without re-running."""
    counts = severity_counts(findings)
    row = ReviewRun(
        repo=repo,
        pr_number=pr_number,
        path=path,
        ref=ref,
        model=model,
        status="done",
        findings=len(findings),
        critical=counts["critical"],
        warning=counts["warning"],
        info=counts["info"],
        tokens_used=tokens_used,
        duration_ms=duration_ms,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.get("/reviews")
def list_reviews(repo: str = "", limit: int = 30, session: Session = Depends(get_session)):
    """Persisted AI-review history (optionally scoped to one repository)."""
    stmt = select(ReviewRun)
    if repo:
        stmt = stmt.where(ReviewRun.repo == repo)
    stmt = stmt.order_by(ReviewRun.created_at.desc()).limit(max(1, min(limit, 200)))
    return [_review_out(row) for row in session.exec(stmt).all()]


@router.get("/findings")
def list_review_findings(
    repo: str = "",
    path: str | None = None,
    pr: int | None = None,
    session: Session = Depends(get_session),
):
    """Persisted AI-review findings (review categories only).

    The Code Analysis page reads these on load so a completed review's
    findings are still there after a reload, instead of only existing in
    the SSE stream of the session that ran it. Static-scan findings live
    under their own categories and are served by the quality/security APIs.
    """
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    stmt = select(Finding).where(
        Finding.repo == repo, Finding.category.in_(list(REVIEW_CATEGORIES))  # type: ignore[attr-defined]
    )
    if path:
        stmt = stmt.where(Finding.path == path)
    if pr is not None:
        pr_row = _pr_row(session, repo, pr)
        stmt = stmt.where(Finding.pr_id == (pr_row.id if pr_row else -1))
    stmt = stmt.order_by(Finding.id)
    return [_finding_out(row) for row in session.exec(stmt).all()]


@router.get("/reviews/{run_id}")
def get_review(run_id: int, session: Session = Depends(get_session)):
    row = session.get(ReviewRun, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "REVIEW_NOT_FOUND"}})
    return _review_out(row)


class AnalyzeBody(BaseModel):
    repo: str
    pr: int | None = None
    file: str | None = None
    ref: str | None = None
    model: str = settings.default_model
    fail: str | None = None


class FixBody(BaseModel):
    finding_id: str
    target_file: str = ""
    repo: str | None = None


@router.post("/analyze")
async def analyze(body: AnalyzeBody, session: Session = Depends(get_session)):
    require = ReviewContext(repo=body.repo, pr=body.pr, file=body.file, ref=body.ref, model=body.model)
    try:
        repo = repo_identity(session, body.repo)
        result, allowed, default_path = await _review(require, body.fail)
    except HTTPException:
        raise
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    findings = _persist(
        session,
        parse_findings(result["text"], allowed, default_path),
        repo,
        body.pr,
        default_path,
    )
    usage = result.get("usage", {}) or {}
    tokens_used = int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0))
    latency_ms = int(usage.get("latency_ms", 0))
    run = _record_review(
        session, repo, body.pr, body.file or default_path, body.ref or "", body.model,
        findings, tokens_used, latency_ms,
    )
    return {
        "repo": repo,
        "findings": findings,
        "tokensUsed": tokens_used,
        "latencyMs": latency_ms,
        "runId": run.id,
    }


@router.get("/analyze/stream")
async def analyze_stream(
    request: Request,
    repo: str = "",
    pr: int | None = None,
    file: str | None = None,
    ref: str | None = None,
    model: str = settings.default_model,
    fail: str | None = None,
):
    async def gen():
        if not repo or (pr is None and not file):
            yield {
                "data": json.dumps(
                    {"error": {"code": "REVIEW_TARGET_REQUIRED", "message": "pass repo and pr or file"}}
                )
            }
            yield {"data": "[DONE]"}
            return
        yield {"data": json.dumps({"status": "reviewing", "repo": repo, "pr": pr, "file": file})}
        body = ReviewContext(repo=repo, pr=pr, file=file, ref=ref, model=model)
        try:
            result, allowed, default_path = await _review(body, fail)
        except LLMError as exc:
            audit.log("llm_error", "code-review", "chat", {"code": exc.code})
            yield {"data": json.dumps({"error": exc.as_error()})}
            yield {"data": "[DONE]"}
            return
        except (httpx.HTTPError, GitHubNotConfigured, HTTPException) as exc:
            if isinstance(exc, HTTPException):
                error = exc.detail.get("error", {"code": "REVIEW_FAILED", "message": str(exc.detail)})
            else:
                mapped = github_error(exc)
                error = mapped.detail["error"]
            yield {"data": json.dumps({"error": error})}
            yield {"data": "[DONE]"}
            return
        if await request.is_disconnected():
            return
        run_id: int | None = None
        with Session(engine) as session:
            try:
                canonical = repo_identity(session, repo)
                findings = _persist(
                    session,
                    parse_findings(result["text"], allowed, default_path),
                    canonical,
                    pr,
                    default_path,
                )
                usage = result.get("usage", {}) or {}
                run = _record_review(
                    session, canonical, pr, file or default_path, ref or "", model, findings,
                    int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0)),
                    int(usage.get("latency_ms", 0)),
                )
                run_id = run.id
            except Exception as exc:  # persistence failure is reported, not hidden
                yield {"data": json.dumps({"error": {"code": "PERSIST_FAILED", "message": str(exc)}})}
                yield {"data": "[DONE]"}
                return
        for finding in findings:
            if await request.is_disconnected():
                return
            yield {"data": json.dumps(finding)}
        yield {"data": json.dumps({"done": True, "count": len(findings), "runId": run_id})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.post("/fixes/apply")
async def apply_fix(body: FixBody, session: Session = Depends(get_session)):
    if not body.finding_id.isdigit():
        raise HTTPException(status_code=400, detail={"error": {"code": "BAD_FINDING_ID"}})
    finding = session.get(Finding, int(body.finding_id))
    if finding is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FINDING_NOT_FOUND"}})

    repo = body.repo or finding.repo
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    if finding.pr_id is None:
        raise HTTPException(
            status_code=409,
            detail={
                "error": {
                    "code": "APPLY_REQUIRES_PR",
                    "message": "This finding came from a file review; open a pull request to apply it.",
                }
            },
        )
    pr_row = session.get(PullRequest, finding.pr_id)
    if pr_row is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "PR_NOT_FOUND"}})

    patch = (finding.suggested_patch or "").strip()
    message = finding.message.strip()
    comment = f"**DevSLM AI review · {finding.severity}/{finding.category}**\n\n{message}"
    if patch:
        comment += f"\n\n```suggestion\n{patch}\n```"
    try:
        created = await github_app.create_pr_comment(
            repo, pr_row.number, comment, path=finding.path, line=finding.line
        )
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc

    finding.status = "applied"
    session.add(finding)
    session.commit()
    audit.log(
        "fix_applied",
        "code-review",
        "post_pr_comment",
        {"finding": finding.id, "repo": repo, "pr": pr_row.number, "comment": created.get("id")},
    )
    return {
        "status": "commented",
        "repo": repo,
        "pr": pr_row.number,
        "path": finding.path,
        "line": finding.line,
        "commentId": created.get("id"),
        "url": created.get("html_url", ""),
    }
