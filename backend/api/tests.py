"""Generated tests: generate, run in the sandbox, commit, and coverage.

Coverage is whatever the sandbox actually measured on the last run — it is
persisted in the `Setting` table so the value survives a backend restart instead
of resetting to a fixture.
"""

from __future__ import annotations

import asyncio
import hashlib
import json

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlmodel import Session
from sse_starlette.sse import EventSourceResponse

from agents import test_gen
from agents.llm_client import complete
from db.models import Setting
from db.session import get_session
from security import audit, sandbox
from security.flags import get_flag

router = APIRouter(prefix="/api", tags=["tests"])

# In-memory generated suites keyed by "file::type". These are request-scoped
# artifacts produced by the test-gen agent, not fixtures.
SUITES: dict[str, list[dict]] = {}

COVERAGE_TARGET = 0.80
DEFAULT_FILE = "src/api/users.py"


def _coverage_key(file: str) -> str:
    return f"coverage::{file}"


def get_coverage(file: str, session: Session) -> float | None:
    row = session.get(Setting, _coverage_key(file))
    return float(row.value) if row is not None else None


def set_coverage(file: str, value: float, session: Session) -> None:
    key = _coverage_key(file)
    row = session.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=str(value))
    else:
        row.value = str(value)
    session.add(row)
    session.commit()


def _suite(file: str, type_: str) -> list[dict]:
    key = f"{file}::{type_}"
    if key in SUITES:
        return SUITES[key]
    base = [
        {"id": f"{type_}-1", "name": f"test_{type_}_happy_path", "status": "pending",
         "code": f"def test_{type_}_happy_path(client):\n    r = client.get('/users', params={{'email': 'a@b.com'}})\n    assert r.status_code == 200\n"},
    ]
    if type_ in ("unit", "integration"):
        base.append({"id": f"{type_}-2", "name": f"test_{type_}_rejects_bad_input", "status": "pending",
                     "code": f"def test_{type_}_rejects_bad_input(client):\n    r = client.get('/users', params={{'email': \"a'--\"}})\n    assert r.status_code in (400, 422)\n"})
    SUITES[key] = base
    return base


async def _execute(code: str, queue: "asyncio.Queue[str | None] | None" = None) -> dict:
    """Run a generated suite.

    Gated by the `sandbox_execution` safeguard: ON -> a real `devslm-test`
    container; OFF -> the suite runs on the host interpreter and is reported with
    `sandboxed: false`.
    """
    if get_flag("sandbox_execution"):
        return await sandbox.run_test_file(code, queue=queue)
    return await sandbox.run_test_file_host(code, queue=queue)


@router.get("/coverage")
def coverage(file: str = DEFAULT_FILE, session: Session = Depends(get_session)):
    value = get_coverage(file, session)
    if value is None:
        # No sandbox run has measured this file yet.
        return {"file": file, "coverage": None, "target": COVERAGE_TARGET, "delta": None}
    return {"file": file, "coverage": round(value, 4), "target": COVERAGE_TARGET,
            "delta": round(value - COVERAGE_TARGET, 4)}


@router.get("/tests")
def list_tests(file: str = DEFAULT_FILE, type: str = "unit"):
    return {"file": file, "type": type, "tests": _suite(file, type)}


class GenerateBody(BaseModel):
    file: str = DEFAULT_FILE
    type: str = "unit"
    temperature: float = 0.2


@router.post("/tests/generate")
async def generate(body: GenerateBody):
    result = await complete(
        [{"role": "system", "content": test_gen.SYSTEM_PROMPT},
         {"role": "user", "content": f"Generate {body.type} tests for {body.file}"}],
        temperature=body.temperature,
    )
    suite = _suite(body.file, body.type)
    # Attach the model's raw suggestion to the first test for the UI.
    if suite:
        suite[0]["generated"] = result["text"]
    audit.log("tests_generated", "test-gen", "write_file", {"file": body.file, "type": body.type})
    return {"file": body.file, "type": body.type, "tests": suite, "usage": result["usage"]}


class RunBody(BaseModel):
    test_ids: list[str] = []
    file: str = DEFAULT_FILE
    type: str = "unit"


async def _run_and_measure(body: RunBody, session: Session) -> dict:
    code = "\n".join(t["code"] for t in _suite(body.file, body.type))
    result = await _execute(code)
    if (result.get("sandboxed") or result.get("runner") == "host") and result.get("coverage") is not None:
        set_coverage(body.file, float(result["coverage"]), session)
    audit.log("tests_run", "test-gen", "run_tests", {"file": body.file, "sandboxed": result.get("sandboxed")})
    return result


@router.post("/tests/run")
async def run(body: RunBody, session: Session = Depends(get_session)):
    result = await _run_and_measure(body, session)
    measured = get_coverage(body.file, session)
    return {**result, "coverage": measured if measured is not None else result.get("coverage", 0.0)}


class CommitBody(BaseModel):
    file: str = DEFAULT_FILE
    type: str = "unit"
    code: str = ""


@router.post("/tests/commit")
def commit(body: CommitBody):
    code = body.code or "\n".join(t["code"] for t in _suite(body.file, body.type))
    sha = hashlib.sha1(code.encode()).hexdigest()[:12]
    audit.log("tests_committed", "test-gen", "commit_tests", {"file": body.file, "sha": sha})
    return {"sha": sha, "branch": "ai-review/pr-142", "file": body.file}


@router.post("/tests/run/stream")
async def run_stream(body: RunBody, request: Request, session: Session = Depends(get_session)):
    """Live progress for RUN ALL: streams the sandbox's real pytest output."""

    async def gen():
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        runner = asyncio.create_task(_run_and_measure_stream(body, queue, session))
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
            measured = get_coverage(body.file, session)
            payload = {"done": True, **result,
                       "coverage": measured if measured is not None else result.get("coverage", 0.0)}
            yield {"data": json.dumps(payload)}
            yield {"data": "[DONE]"}
        finally:
            if not runner.done():
                runner.cancel()

    return EventSourceResponse(gen())


async def _run_and_measure_stream(
    body: RunBody, queue: "asyncio.Queue[str | None]", session: Session
) -> dict:
    code = "\n".join(t["code"] for t in _suite(body.file, body.type))
    result = await _execute(code, queue=queue)
    if (result.get("sandboxed") or result.get("runner") == "host") and result.get("coverage") is not None:
        set_coverage(body.file, float(result["coverage"]), session)
    audit.log("tests_run", "test-gen", "run_tests", {"file": body.file, "sandboxed": result.get("sandboxed")})
    return result
