"""LLMOps tracing: wrap every inference call and record a trace row."""

from __future__ import annotations

from sqlmodel import Session

from db.models import LLMTrace
from db.session import engine

# Rough blended price per 1K tokens (demo only).
PRICE_PER_1K_TOKENS = 0.0009


def record(
    model: str,
    thread_id: str,
    prompt: str,
    completion: str,
    usage: dict,
) -> LLMTrace:
    tokens_in = int(usage.get("prompt_tokens", 0))
    tokens_out = int(usage.get("completion_tokens", 0))
    trace = LLMTrace(
        model=model,
        thread_id=thread_id,
        prompt=prompt[:4000],
        completion=completion[:4000],
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=int(usage.get("latency_ms", 0)),
        ttft_ms=int(usage.get("ttft_ms", 0)),
        cost_usd=round((tokens_in + tokens_out) / 1000 * PRICE_PER_1K_TOKENS, 5),
    )
    with Session(engine) as session:
        session.add(trace)
        session.commit()
        session.refresh(trace)
    return trace
