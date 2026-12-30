"""Per-run autonomy budget for agent workflows.

An autonomous multi-agent run can loop, retry and call tools; without a ceiling
it could burn unbounded tokens, cost and wall-clock time. ``AutonomyBudget`` is
the hard limit: each node execution and tool call is *charged* against it, and a
run that exceeds any dimension raises ``BudgetExceeded`` so the workflow stops
cleanly and reports *why* instead of looping or spending without bound.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from config import settings


class BudgetExceeded(RuntimeError):
    """Raised when a run exceeds one of its autonomy limits."""

    def __init__(self, reason: str, snapshot: dict):
        super().__init__(reason)
        self.reason = reason
        self.snapshot = snapshot


@dataclass
class AutonomyBudget:
    max_steps: int
    max_tokens: int
    max_cost_usd: float
    max_seconds: float
    steps: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    started: float = field(default_factory=time.monotonic)

    @classmethod
    def from_settings(cls) -> "AutonomyBudget":
        return cls(
            max_steps=settings.autonomy_max_steps,
            max_tokens=settings.autonomy_max_tokens,
            max_cost_usd=settings.autonomy_max_cost_usd,
            max_seconds=settings.autonomy_max_seconds,
        )

    @property
    def elapsed_s(self) -> float:
        return round(time.monotonic() - self.started, 3)

    def charge(self, *, steps: int = 0, tokens: int = 0, cost_usd: float = 0.0) -> None:
        """Add usage and raise ``BudgetExceeded`` if any limit is now exceeded."""
        self.steps += steps
        self.tokens += tokens
        self.cost_usd = round(self.cost_usd + cost_usd, 6)
        if self.steps > self.max_steps:
            raise BudgetExceeded(f"max_steps ({self.max_steps}) exceeded", self.snapshot())
        if self.tokens > self.max_tokens:
            raise BudgetExceeded(f"max_tokens ({self.max_tokens}) exceeded", self.snapshot())
        if self.cost_usd > self.max_cost_usd:
            raise BudgetExceeded(f"max_cost_usd ({self.max_cost_usd}) exceeded", self.snapshot())
        if self.elapsed_s > self.max_seconds:
            raise BudgetExceeded(f"max_seconds ({self.max_seconds}) exceeded", self.snapshot())

    def snapshot(self) -> dict:
        return {
            "steps": self.steps,
            "tokens": self.tokens,
            "costUsd": self.cost_usd,
            "elapsedS": self.elapsed_s,
            "limits": {
                "maxSteps": self.max_steps,
                "maxTokens": self.max_tokens,
                "maxCostUsd": self.max_cost_usd,
                "maxSeconds": self.max_seconds,
            },
        }
