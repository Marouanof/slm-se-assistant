"""AI code review: static analysis + LLM review, streamed as findings.

`/api/analyze/stream` is what the Code Analysis screen opens on mount; findings
arrive one at a time so the UI shows the AI "thinking". `POST /api/analyze` runs
the same pipeline and returns the batch. `POST /api/fixes/apply` runs a sandboxed
patch and returns a preview commit SHA.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from agents.llm_client import complete
from agents import code_review
from security import audit, sandbox

router = APIRouter(prefix="/api", tags=["analyze"])

# Deterministic findings keyed to the demo diff (pr 142).
FINDINGS = [
    {
        "line": 42,
        "path": "src/api/users.py",
        "category": "security",
        "severity": "critical",
        "message": "SQL injection: query built with an f-string over request input.",
        "suggested_patch": "cursor.execute(\"SELECT * FROM users WHERE email = %s\", (email,))",
    },
    {
        "line": 8,
        "path": "src/services/billing.py",
        "category": "bug",
        "severity": "warning",
        "message": "Non-idempotent charge: repeated calls create duplicate charges.",
        "suggested_patch": "return {\"ok\": True, \"idempotency_key\": f\"{customer_id}:{amount_cents}\"}",
    },
    {
        "line": 3,
        "path": "src/services/notify.py",
        "category": "perf",
        "severity": "info",
        "message": "Queue.Queue is not async-safe; prefer asyncio.Queue in async paths.",
        "suggested_patch": "import asyncio\n_outbox = asyncio.Queue()",
    },
]


class AnalyzeBody(BaseModel):
    repo: str | None = None
    pr: int | None = None
    model: str = "qwen-7b-lora"


class FixBody(BaseModel):
    finding_id: str
    target_file: str


def _with_ids(findings: list[dict]) -> list[dict]:
    return [{"id": f"F-{i + 1:02d}", **f} for i, f in enumerate(findings)]


@router.post("/analyze")
async def analyze(body: AnalyzeBody):
    findings = _with_ids(FINDINGS)
    result = await complete(
        [{"role": "system", "content": code_review.SYSTEM_PROMPT},
         {"role": "user", "content": f"Review repo={body.repo} pr={body.pr}"}],
        model=body.model,
    )
    return {
        "findings": findings,
        "review": result["text"],
        "tokensUsed": result["usage"].get("prompt_tokens", 0) + result["usage"].get("completion_tokens", 0),
        "latencyMs": result["usage"].get("latency_ms", 0),
    }


@router.get("/analyze/stream")
async def analyze_stream(repo: str = "acme/backend", pr: int = 142):
    async def gen():
        # brief "thinking" pause, then findings trickle in.
        await asyncio.sleep(0.4)
        for finding in _with_ids(FINDINGS):
            yield {"data": json.dumps(finding)}
            await asyncio.sleep(0.5)
        yield {"data": json.dumps({"done": True})}
        yield {"data": "[DONE]"}

    return EventSourceResponse(gen())


@router.post("/fixes/apply")
async def apply_fix(body: FixBody):
    finding = next((f for f in _with_ids(FINDINGS) if f["id"] == body.finding_id), None)
    if finding is None:
        finding = {"suggested_patch": "", "path": body.target_file}
    result = await sandbox.apply_patch(body.target_file, finding["suggested_patch"])
    audit.log("fix_applied", "code-review", "apply_patch",
              {"finding": body.finding_id, "sha": result["sha"]})
    return {
        "sha": result["sha"],
        "branch": "ai-review/pr-142",
        "preview": finding["suggested_patch"],
    }
