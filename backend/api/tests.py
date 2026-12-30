"""Generated tests: generate from real repository files, run them in the
sandbox against those files, measure real coverage, and commit the suite to a
real GitHub branch. Nothing here is hard-coded: an empty suite stays empty.
"""

from __future__ import annotations

import asyncio
import json
import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from agents import test_gen
from agents.llm_client import complete
from api.common import github_error, repo_identity
from config import settings
from db.models import AgentRun, GeneratedSuite, Setting, utcnow
from db.session import engine, get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured
from security import audit, sandbox
from security.flags import get_flag

router = APIRouter(prefix="/api", tags=["tests"])

COVERAGE_TARGET = 0.80
MAX_REPO_FILES = 20
MAX_SOURCE_CHARS = 20_000  # prompt budget for generation only
MAX_EXEC_SOURCE_CHARS = 500_000  # execution payloads must be complete files
_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.MULTILINE)
_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)
_CODE_FENCE = re.compile(r"```(?:python|py)?\s*(.*?)```", re.DOTALL)


def _coverage_key(repo: str, path: str) -> str:
    return f"coverage::{repo}::{path}"


def _repo_coverage_key(repo: str) -> str:
    return f"coverage::{repo}"


def get_coverage(repo: str, path: str | None, session: Session) -> float | None:
    key = _coverage_key(repo, path) if path else _repo_coverage_key(repo)
    row = session.get(Setting, key)
    return float(row.value) if row is not None else None


def clear_coverage(repo: str, path: str, session: Session) -> None:
    """Drop a stale measurement (e.g. legacy 0.0 from a collection-error run)."""
    for key in (_coverage_key(repo, path), _repo_coverage_key(repo)):
        row = session.get(Setting, key)
        if row is not None:
            session.delete(row)
    session.commit()


def set_coverage(repo: str, path: str, value: float, session: Session) -> None:
    for key in (_coverage_key(repo, path), _repo_coverage_key(repo)):
        row = session.get(Setting, key)
        if row is None:
            row = Setting(key=key, value=str(value))
        else:
            row.value = str(value)
        session.add(row)
    session.commit()


def _suite_row(session: Session, repo: str, path: str, type_: str) -> GeneratedSuite | None:
    return session.exec(
        select(GeneratedSuite).where(
            GeneratedSuite.repo == repo,
            GeneratedSuite.path == path,
            GeneratedSuite.type == type_,
        )
    ).first()


def get_suite(session: Session, repo: str, path: str, type_: str) -> list[dict]:
    row = _suite_row(session, repo, path, type_)
    if row is None:
        return []
    try:
        return json.loads(row.tests or "[]")
    except ValueError:
        return []


def get_last_result(session: Session, repo: str, path: str, type_: str) -> dict | None:
    """The suite's last sandbox result, or None when it has never been run.

    Persisted on the suite row by every run/heal path so the Tests page can
    rehydrate its KPIs (passed/failed, assertions, runtime, coverage) on
    load instead of showing empty placeholders after a reload.
    """
    row = _suite_row(session, repo, path, type_)
    if row is None:
        return None
    try:
        result = json.loads(row.last_result or "{}")
    except ValueError:
        return None
    if not isinstance(result, dict) or "passed" not in result:
        return None
    return result


def _store_suite(
    session: Session, repo: str, path: str, type_: str, tests: list[dict]
) -> GeneratedSuite:
    row = _suite_row(session, repo, path, type_)
    payload = json.dumps(tests)
    if row is None:
        row = GeneratedSuite(repo=repo, path=path, type=type_, tests=payload)
    else:
        row.tests = payload
        row.updated_at = utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


_JSON_DEBRIS = re.compile(
    r'^\s*(?:"""\s*$|\{\s*"(?:name|code)"\s*:|"(?:name|code)"\s*:)'
)


def _clean_chunk(chunk: str) -> str:
    """Drop trailing JSON debris a truncated model reply leaves in a chunk."""
    lines: list[str] = []
    for line in chunk.splitlines():
        if lines and _JSON_DEBRIS.match(line):
            break
        lines.append(line)
    return "\n".join(lines).strip()


_ASSERTION = re.compile(r"\bassert\b|\bassert\w*\s*\(|\braises\s*\(")


def _valid_test_code(code: str) -> bool:
    """A stored case must parse, define a test, and actually assert something.

    A case with no assertion passes vacuously (it exercised code but verified
    nothing — e.g. calling a download worker whose network call fails in the
    sandbox yet nothing checks the outcome), so it is dropped at parse time
    rather than stored and reported as a pass.
    """
    if "def test_" not in code or not _ASSERTION.search(code):
        return False
    try:
        compile(code, "<generated-test>", "exec")
    except SyntaxError:
        return False
    return True


def _parse_suite(text: str, type_: str) -> list[dict]:
    """Parse model output into individual pytest cases.

    Every candidate is validated (must contain a ``test_`` function and
    compile). Invalid chunks — typically debris from a token-truncated reply
    — are dropped instead of being stored and failing collection at run time.
    """
    candidate = text.strip()
    fenced = _JSON_FENCE.search(candidate)
    if fenced:
        candidate = fenced.group(1).strip()
    start, end = candidate.find("["), candidate.rfind("]")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(candidate[start : end + 1])
            if isinstance(parsed, dict):
                parsed = parsed.get("tests", [])
            items = []
            for i, item in enumerate(parsed if isinstance(parsed, list) else []):
                if not isinstance(item, dict):
                    continue
                code = _clean_chunk(str(item.get("code") or ""))
                name = str(item.get("name") or f"test_generated_{i + 1}").strip()
                if code and _valid_test_code(code):
                    items.append(
                        {
                            "id": f"{type_}-{len(items) + 1}",
                            "name": name,
                            "code": code + "\n",
                        }
                    )
            if items:
                return items
        except ValueError:
            pass

    blocks = _CODE_FENCE.findall(text)
    code = "\n\n".join(block.strip() for block in blocks) if blocks else text
    chunks = re.split(r"\n(?=(?:@|def ))", code)
    # Imports belong to every case; carrying them per-chunk keeps each stored
    # case self-contained. Only genuine top-level import lines are collected:
    # in pseudo-JSON replies the text before the first ``def`` is JSON debris
    # (```json, [ { "name": ...), which must never enter the preamble.
    seen_imports: list[str] = []
    for line in code.splitlines():
        stripped = line.strip()
        if re.match(r"(?:from\s+[\w.]+\s+import\b|import\s+[\w.])", stripped) and stripped not in seen_imports:
            seen_imports.append(stripped)
    preamble = "\n".join(seen_imports)
    if preamble:
        try:
            compile(preamble, "<generated-imports>", "exec")
        except SyntaxError:
            preamble = ""
    items: list[dict] = []
    for chunk in chunks:
        cleaned = _clean_chunk(chunk)
        match = re.search(r"def\s+(test_\w+)\s*\(", cleaned)
        if not match:
            continue
        full = f"{preamble}\n\n{cleaned}".strip() if preamble else cleaned
        if not _valid_test_code(full):
            continue
        items.append(
            {
                "id": f"{type_}-{len(items) + 1}",
                "name": match.group(1),
                "code": full + "\n",
            }
        )
    return items


async def _repo_files(repo: str, path: str, ref: str | None = None) -> tuple[dict[str, str], str]:
    """Fetch the target file plus the local modules it imports."""
    if ref is None:
        info = await github_app.get_repo(repo)
        ref = info.get("default_branch") or "main"
    tree = await github_app.get_tree(repo, ref, repo.split("/")[-1])
    paths = github_app.flatten_tree(tree)
    selected: list[str] = [path]
    for part in paths:
        if part.endswith("__init__.py") and path.startswith(part[: -len("__init__.py")]):
            selected.append(part)

    queue = [path]
    while queue and len(selected) < MAX_REPO_FILES:
        current = queue.pop(0)
        content = await github_app.get_file(repo, current, ref=ref)
        if content is None:
            continue
        for match in _IMPORT.finditer(content):
            module = (match.group(1) or match.group(2) or "").strip()
            if not module or module.startswith("."):
                continue
            base = module.replace(".", "/")
            for candidate in (f"{base}.py", f"{base}/__init__.py"):
                if candidate in paths and candidate not in selected:
                    selected.append(candidate)
                    queue.append(candidate)

    files: dict[str, str] = {}
    for candidate in selected[:MAX_REPO_FILES]:
        content = await github_app.get_file(repo, candidate, ref=ref)
        if content is not None:
            # Execution needs the complete file: truncating at the prompt
            # limit (20k) cut a 24k source mid-statement -> SyntaxError.
            files[candidate] = content[:MAX_EXEC_SOURCE_CHARS]
    return files, _target_module(path)


def _target_module(path: str) -> str:
    stem = path[:-3] if path.endswith(".py") else path
    if stem.endswith("/__init__"):
        stem = stem[: -len("/__init__")]
    return stem.replace("/", ".")


async def _execute(
    code: str,
    files: dict[str, str],
    target: str,
    filename: str = "test_generated.py",
    queue: "asyncio.Queue[str | None] | None" = None,
) -> dict:
    if get_flag("sandbox_execution"):
        return await sandbox.run_test_file(code, filename=filename, queue=queue, files=files, target=target)
    return await sandbox.run_test_file_host(code, filename=filename, queue=queue, files=files, target=target)


def _raise_if_unavailable(result: dict) -> None:
    if result.get("error") == "SANDBOX_UNAVAILABLE":
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "SANDBOX_UNAVAILABLE", "message": result.get("output", "")}},
        )


@router.get("/coverage")
def coverage(
    repo: str = "",
    path: str | None = None,
    session: Session = Depends(get_session),
):
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    value = get_coverage(repo, path, session)
    return {
        "repo": repo,
        "file": path,
        "coverage": round(value, 4) if value is not None else None,
        "target": COVERAGE_TARGET,
        "delta": round(value - COVERAGE_TARGET, 4) if value is not None else None,
    }


@router.get("/tests")
def list_tests(
    repo: str = "",
    path: str = "",
    type: str = "unit",
    session: Session = Depends(get_session),
):
    if not repo or not path:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_AND_PATH_REQUIRED"}})
    return {
        "repo": repo,
        "file": path,
        "type": type,
        "tests": get_suite(session, repo, path, type),
        "lastResult": get_last_result(session, repo, path, type),
    }


class GenerateBody(BaseModel):
    repo: str
    path: str
    type: str = "unit"
    model: str = settings.default_model
    temperature: float = 0.2
    pr: int | None = None  # regression tests pin the change set of this PR


# Per-type scaffolding so "integration"/"api"/"regression" produce genuinely
# different suites rather than a prompt hint that changes nothing.
_TEST_TYPE_INSTRUCTIONS = {
    "unit": "Write focused unit tests that call the functions directly, covering the happy path plus edge cases (empty input, boundaries, error branches).",
    "integration": "Write integration tests that drive the module end-to-end through its public entry points, wiring its real collaborators (no mocking of the module under test).",
    "api": "Write API tests using fastapi.testclient.TestClient against the app object, asserting status codes and response bodies.",
    "regression": "Write regression tests that pin the exact behaviour changed below, so the defect cannot silently return.",
}


@router.post("/tests/generate")
async def generate(body: GenerateBody, session: Session = Depends(get_session)):
    repo = repo_identity(session, body.repo)
    try:
        content = await github_app.get_file(repo, body.path)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    if content is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": body.path}})

    instruction = _TEST_TYPE_INSTRUCTIONS.get(body.type, _TEST_TYPE_INSTRUCTIONS["unit"])
    diff_block = ""
    if body.type == "regression" and body.pr:
        try:
            diff = await github_app.get_pull_diff(repo, body.pr)
        except (httpx.HTTPError, GitHubNotConfigured):
            diff = ""
        if diff:
            diff_block = f"\n\nChange set to pin (PR #{body.pr}):\n```diff\n{diff[:8000]}\n```"

    prompt = [
        {
            "role": "system",
            "content": (
                f"{test_gen.SYSTEM_PROMPT}\n\n{instruction}\n\n"
                "Return only a JSON array of test cases. Each item: "
                '{"name": "test_...", "code": "<complete pytest function importing the real module>"}. '
                "Return AT MOST 4 test cases, each at most 20 lines, each code string fully "
                "self-contained (its own imports). Keep every string valid: no truncation, "
                "no trailing commas inside code. "
                "Use only the standard library, pytest, and modules present in the supplied file. "
                "Do not invent APIs that are not in the file. "
                "EVERY test MUST contain at least one assert (or pytest.raises) on a real "
                "return value or side effect of the code under test — a test that merely "
                "calls code without asserting is rejected. "
                "NEVER perform live network/file downloads or start GUI event loops: "
                "monkeypatch external collaborators (e.g. yt_dlp.YoutubeDL, requests, Qt) "
                "with fakes, and prefer asserting on pure/logic methods (parsing, cleaning, "
                "post-processing, option/config handling) whose output can be checked exactly."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Repository: {repo}\nFile: {body.path}\nTest type: {body.type}\n\n"
                f"File content:\n```python\n{content[:MAX_SOURCE_CHARS]}\n```{diff_block}"
            ),
        },
    ]
    result = await complete(prompt, model=body.model, temperature=body.temperature, max_tokens=2048)
    tests = _parse_suite(result["text"], body.type)
    if not tests:
        raise HTTPException(
            status_code=422,
            detail={"error": {"code": "GENERATION_EMPTY", "message": "model returned no parsable test cases"}},
        )

    stored = _store_suite(session, repo, body.path, body.type, tests)
    # A freshly generated suite has not been executed yet: drop the previous
    # suite's result/coverage so the page never shows stale statistics for
    # tests that have not run.
    stored.last_result = "{}"
    stored.updated_at = utcnow()
    session.add(stored)
    session.commit()
    clear_coverage(repo, body.path, session)
    session.add(AgentRun(agent_id="test-gen", thread_id=f"tests:{repo}:{body.path}", status="done",
                         node="generate", tests_generated=len(tests)))
    session.commit()
    audit.log("tests_generated", "test-gen", "generate", {"repo": repo, "path": body.path, "type": body.type})
    return {"repo": repo, "file": body.path, "type": body.type, "tests": tests, "usage": result["usage"]}


class RunBody(BaseModel):
    repo: str
    path: str
    type: str = "unit"
    test_ids: list[str] = []
    ref: str | None = None


def _selected_code(suite: list[dict], test_ids: list[str]) -> str:
    selected = [t for t in suite if not test_ids or t.get("id") in test_ids]
    return "\n\n".join(t.get("code", "") for t in selected)


async def _run_and_measure(body: RunBody, session: Session) -> dict:
    repo = body.repo
    suite = get_suite(session, repo, body.path, body.type)
    if not suite:
        raise HTTPException(status_code=409, detail={"error": {"code": "NO_SUITE", "message": "generate tests first"}})
    code = _selected_code(suite, body.test_ids)
    try:
        files, target = await _repo_files(repo, body.path, body.ref)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    filename = f"test_{re.sub(r'[^A-Za-z0-9_]', '_', body.path)}.py"
    result = await _execute(code, files, target, filename=filename)
    _raise_if_unavailable(result)
    if result.get("coverage") is not None:
        set_coverage(repo, body.path, float(result["coverage"]), session)
    else:
        clear_coverage(repo, body.path, session)
    row = _suite_row(session, repo, body.path, body.type)
    if row is not None:
        row.last_result = json.dumps(result)
        row.updated_at = utcnow()
        session.add(row)
        session.commit()
    audit.log("tests_run", "test-gen", "run_tests",
              {"repo": repo, "path": body.path, "sandboxed": result.get("sandboxed")})
    return result


@router.post("/tests/run")
async def run(body: RunBody, session: Session = Depends(get_session)):
    result = await _run_and_measure(body, session)
    measured = get_coverage(body.repo, body.path, session)
    return {**result, "coverage": measured if measured is not None else result.get("coverage")}


class CommitBody(BaseModel):
    repo: str
    path: str
    type: str = "unit"
    code: str = ""


def _test_file_path(path: str) -> str:
    directory, _, name = path.rpartition("/")
    stem = name[:-3] if name.endswith(".py") else name
    if stem == "__init__":
        stem = (directory or "package").split("/")[-1]
    filename = f"test_{re.sub(r'[^A-Za-z0-9_]', '_', stem)}_generated.py"
    return f"{directory}/{filename}" if directory else filename


@router.post("/tests/commit")
async def commit(body: CommitBody, session: Session = Depends(get_session)):
    repo = repo_identity(session, body.repo)
    suite = get_suite(session, repo, body.path, body.type)
    code = body.code or "\n\n".join(t.get("code", "") for t in suite)
    if not code.strip():
        raise HTTPException(status_code=409, detail={"error": {"code": "NO_TESTS", "message": "nothing to commit"}})
    test_path = _test_file_path(body.path)
    branch = f"devslm/tests/{re.sub(r'[^A-Za-z0-9._/-]', '-', body.path).strip('/').replace('/', '-')}"
    try:
        result = await github_app.commit_file(
            repo,
            test_path,
            code,
            branch,
            f"test: add AI-generated {body.type} tests for {body.path}",
        )
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    audit.log("tests_committed", "test-gen", "commit_tests",
              {"repo": repo, "path": test_path, "sha": result["sha"]})
    return {**result, "repo": repo, "source": body.path}


@router.post("/tests/run/stream")
async def run_stream(body: RunBody, request: Request):
    """Live progress for RUN ALL: streams the sandbox's real pytest output."""

    async def gen():
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        runner = asyncio.create_task(_run_and_measure_stream(body, queue))
        seen = 0
        try:
            while True:
                if await request.is_disconnected():
                    runner.cancel()
                    return
                line = await queue.get()
                if line is None:
                    break
                seen += 1
                yield {"data": json.dumps({"step": line, "progress": min(95, 10 + seen * 6)})}
            result = await runner
            with Session(engine) as session:
                measured = get_coverage(body.repo, body.path, session)
            payload = {"done": True, **result,
                       "coverage": measured if measured is not None else result.get("coverage")}
            yield {"data": json.dumps(payload)}
            yield {"data": "[DONE]"}
        except HTTPException as exc:
            yield {"data": json.dumps({"error": exc.detail.get("error", {"code": "RUN_FAILED"})})}
            yield {"data": "[DONE]"}
        except Exception as exc:
            yield {"data": json.dumps({"error": {"code": "RUN_FAILED", "message": str(exc)}})}
            yield {"data": "[DONE]"}
        finally:
            if not runner.done():
                runner.cancel()

    return EventSourceResponse(gen())


async def _run_and_measure_stream(
    body: RunBody, queue: "asyncio.Queue[str | None]"
) -> dict:
    with Session(engine) as session:
        suite = get_suite(session, body.repo, body.path, body.type)
    if not suite:
        queue.put_nowait(None)
        raise HTTPException(status_code=409, detail={"error": {"code": "NO_SUITE", "message": "generate tests first"}})
    code = _selected_code(suite, body.test_ids)
    try:
        files, target = await _repo_files(body.repo, body.path, body.ref)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        queue.put_nowait(None)
        raise github_error(exc) from exc
    filename = f"test_{re.sub(r'[^A-Za-z0-9_]', '_', body.path)}.py"
    result = await _execute(code, files, target, filename=filename, queue=queue)
    if result.get("error") == "SANDBOX_UNAVAILABLE":
        raise HTTPException(
            status_code=503,
            detail={"error": {"code": "SANDBOX_UNAVAILABLE", "message": result.get("output", "")}},
        )
    with Session(engine) as session:
        if result.get("coverage") is not None:
            set_coverage(body.repo, body.path, float(result["coverage"]), session)
        else:
            clear_coverage(body.repo, body.path, session)
        row = _suite_row(session, body.repo, body.path, body.type)
        if row is not None:
            row.last_result = json.dumps(result)
            row.updated_at = utcnow()
            session.add(row)
            session.commit()
    audit.log("tests_run", "test-gen", "run_tests",
              {"repo": body.repo, "path": body.path, "sandboxed": result.get("sandboxed")})
    return result


class HealBody(BaseModel):
    repo: str
    path: str
    type: str = "unit"
    test_ids: list[str] = []
    ref: str | None = None
    model: str = settings.default_model
    max_iterations: int = 2


def _is_failing(result: dict) -> bool:
    return bool(result.get("failed")) or bool(result.get("errors")) or bool(result.get("collectionError"))


def _result_summary(result: dict) -> dict:
    return {
        "passed": result.get("passed", 0),
        "failed": result.get("failed", 0),
        "errors": result.get("errors", 0),
        "coverage": result.get("coverage"),
        "sandboxed": result.get("sandboxed", False),
        "output": (result.get("output") or "")[-20000:],
    }


async def _propose_fix(repo: str, body: HealBody, suite: list[dict], result: dict) -> list[dict]:
    """Ask the model to correct the failing tests; return [] when unchanged."""
    code = _selected_code(suite, body.test_ids)
    prompt = [
        {
            "role": "system",
            "content": (
                f"{test_gen.SYSTEM_PROMPT}\n\nSome generated tests are failing. Fix ONLY the "
                "tests so they pass against the real module — never weaken an assertion to hide a "
                "genuine failure. Return the corrected tests as the same JSON array format: "
                '[{"name": "test_...", "code": "..."}].'
            ),
        },
        {
            "role": "user",
            "content": (
                f"Repository: {repo}\nFile: {body.path}\nFailing tests:\n```python\n{code[:8000]}\n```\n\n"
                f"Test output:\n```\n{(result.get('output') or '')[-4000:]}\n```"
            ),
        },
    ]
    reply = await complete(prompt, model=body.model, temperature=0.1, max_tokens=2048)
    fixed = _parse_suite(reply["text"], body.type)
    if not fixed or _selected_code(fixed, body.test_ids) == code:
        return []
    return fixed


@router.post("/tests/heal")
async def heal(body: HealBody, session: Session = Depends(get_session)):
    """Detect failing tests and propose a fix, re-running until they pass.

    A bounded self-heal loop: run the stored suite in the sandbox, and while it
    fails feed the real failure output back to the model to correct the tests,
    re-running each revision. It stops when the suite passes, the model stops
    changing it, or ``max_iterations`` is reached. Every returned figure is the
    sandbox's own — nothing is fabricated to claim a pass.
    """
    repo = repo_identity(session, body.repo)
    suite = get_suite(session, repo, body.path, body.type)
    if not suite:
        raise HTTPException(
            status_code=409, detail={"error": {"code": "NO_SUITE", "message": "generate tests first"}}
        )
    try:
        files, target = await _repo_files(repo, body.path, body.ref)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    filename = f"test_{re.sub(r'[^A-Za-z0-9_]', '_', body.path)}.py"

    max_iterations = max(1, min(int(body.max_iterations), 4))
    current = suite
    before: dict | None = None
    after: dict | None = None
    attempts = 0
    for step in range(max_iterations + 1):
        result = await _execute(_selected_code(current, body.test_ids), files, target, filename=filename)
        _raise_if_unavailable(result)
        before = before or result
        after = result
        if not _is_failing(result) or step == max_iterations:
            break
        fixed = await _propose_fix(repo, body, current, result)
        if not fixed:
            break
        current = fixed
        attempts += 1

    if current is not suite:
        _store_suite(session, repo, body.path, body.type, current)
    if after.get("coverage") is not None:
        set_coverage(repo, body.path, float(after["coverage"]), session)
    else:
        clear_coverage(repo, body.path, session)
    row = _suite_row(session, repo, body.path, body.type)
    if row is not None:
        row.last_result = json.dumps(after)
        row.updated_at = utcnow()
        session.add(row)
        session.commit()
    audit.log("tests_healed", "test-gen", "heal_tests",
              {"repo": repo, "path": body.path, "attempts": attempts,
               "healed": not _is_failing(after)})
    return {
        "repo": repo,
        "file": body.path,
        "type": body.type,
        "attempts": attempts,
        "healed": not _is_failing(after),
        "before": _result_summary(before),
        "after": _result_summary(after),
        "tests": current,
    }
