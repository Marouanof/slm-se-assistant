"""Generated tests: generate, run in the sandbox, commit, and coverage."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agents import test_gen
from agents.llm_client import complete
from security import audit, sandbox

router = APIRouter(prefix="/api", tags=["tests"])

# In-memory generated suites keyed by "file::type".
SUITES: dict[str, list[dict]] = {}

# Latest measured coverage per file (updated by each run so the bar moves).
LAST_COVERAGE: dict[str, float] = {}
BASE_COVERAGE = 0.87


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


@router.get("/coverage")
def coverage(file: str = "src/api/users.py"):
    value = LAST_COVERAGE.get(file, BASE_COVERAGE)
    target = 0.80
    return {"file": file, "coverage": round(value, 4), "target": target,
            "delta": round(value - target, 4)}


@router.get("/tests")
def list_tests(file: str = "src/api/users.py", type: str = "unit"):
    return {"file": file, "type": type, "tests": _suite(file, type)}


class GenerateBody(BaseModel):
    file: str = "src/api/users.py"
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
    file: str = "src/api/users.py"
    type: str = "unit"


@router.post("/tests/run")
async def run(body: RunBody):
    code = "\n".join(t["code"] for t in _suite(body.file, body.type))
    result = await sandbox.run_test_file(code)
    if "coverage" in result:
        LAST_COVERAGE[body.file] = float(result["coverage"])
    audit.log("tests_run", "test-gen", "run_tests", {"file": body.file})
    return {**result, "coverage": LAST_COVERAGE.get(body.file, BASE_COVERAGE)}


class CommitBody(BaseModel):
    file: str = "src/api/users.py"
    type: str = "unit"
    code: str = ""


@router.post("/tests/commit")
def commit(body: CommitBody):
    code = body.code or "\n".join(t["code"] for t in _suite(body.file, body.type))
    sha = hashlib.sha1(code.encode()).hexdigest()[:12]
    audit.log("tests_committed", "test-gen", "commit_tests", {"file": body.file, "sha": sha})
    return {"sha": sha, "branch": "ai-review/pr-142", "file": body.file}


@router.post("/tests/run/stream")
async def run_stream(body: RunBody):
    """Live progress for RUN ALL."""
    async def gen():
        for i, percent in enumerate([10, 35, 60, 85, 100]):
            yield {"data": json.dumps({"progress": percent, "step": f"running batch {i + 1}"})}
        code = "\n".join(t["code"] for t in _suite(body.file, body.type))
        result = await sandbox.run_test_file(code)
        if "coverage" in result:
            LAST_COVERAGE[body.file] = float(result["coverage"])
        yield {"data": json.dumps(
            {"done": True, **result, "coverage": LAST_COVERAGE.get(body.file, BASE_COVERAGE)}
        )}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())
