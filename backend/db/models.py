"""SQLModel table definitions.

The eight core models from the spec (User, Repository, PullRequest, Finding,
AgentRun, ThreatEvent, AuditLog, Approval) plus two support tables:
Setting (runtime safeguard flags) and LLMTrace (LLMOps).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    name: str
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)


class Repository(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner: str
    name: str
    provider: str = "github"
    default_branch: str = "main"
    user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    auto_debug: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)


class PullRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    repo_id: int = Field(foreign_key="repository.id", index=True)
    number: int
    title: str
    author: str
    state: str = "open"
    severity: str = "info"  # info | warning | critical
    files_changed: int = 0
    additions: int = 0
    deletions: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class Finding(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    pr_id: Optional[int] = Field(default=None, foreign_key="pullrequest.id", index=True)
    repo: str = ""  # owner/name the finding belongs to
    path: str
    line: int
    category: str
    severity: str  # info | warning | critical
    message: str
    suggested_patch: str = ""
    status: str = "open"  # open | applied | dismissed
    created_at: datetime = Field(default_factory=utcnow)


class AgentRun(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    agent_id: str = Field(index=True)
    thread_id: str = Field(index=True)
    repo_id: Optional[int] = None
    pr_number: Optional[int] = None
    status: str = "idle"  # idle | running | done | error
    node: str = "done"
    tests_generated: int = 0  # tests produced by this run (feeds the Dashboard KPI)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ThreatEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    category: str  # input_blocked | output_redacted | tool_blocked | approval
    severity: str  # info | warning | critical
    detector: str
    detail: str
    raw_input: str = ""
    action: str = ""
    agent_id: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    action: str
    agent_id: str = ""
    tool_name: str = ""
    user_id: str = ""
    detail: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Approval(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    agent_id: str
    tool_name: str
    payload: str = "{}"
    status: str = "pending"  # pending | approved | denied | timeout
    resolved_by: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    resolved_at: Optional[datetime] = None


class ChatMessage(SQLModel, table=True):
    """One persisted agent-chat message (history per agent + thread)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    agent_id: str = Field(index=True)
    thread_id: str = Field(index=True)
    role: str  # "user" | "assistant"
    content: str
    model: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str


class LLMTrace(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    model: str
    thread_id: str = ""
    prompt: str = ""
    completion: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    ttft_ms: int = 0
    cost_usd: float = 0.0
    created_at: datetime = Field(default_factory=utcnow)


class WorkflowRun(SQLModel, table=True):
    """A CI pipeline run. Written by the GitHub webhook / Actions sync and read by
    the DevOps screen."""

    id: str = Field(primary_key=True)  # GitHub Actions run id
    repo: str = ""  # owner/name
    name: str = "ci"
    branch: str = "main"
    sha: str = ""
    status: str = "completed"  # queued | in_progress | completed
    conclusion: Optional[str] = None  # success | failure | cancelled | None
    url: str = ""
    steps: str = "[]"  # JSON: [{"name": str, "state": str, "logs": [str]}]
    created_at: datetime = Field(default_factory=utcnow)


class Environment(SQLModel, table=True):
    """A deployment environment. `url` is health-checked over HTTP on read."""

    name: str = Field(primary_key=True)  # staging | canary | production
    version: str = ""
    previous_version: str = ""
    url: str = ""
    updated_at: datetime = Field(default_factory=utcnow)


class GeneratedSuite(SQLModel, table=True):
    """A model-generated test suite for one repository file."""

    id: Optional[int] = Field(default=None, primary_key=True)
    repo: str = Field(index=True)
    path: str = Field(index=True)
    type: str = "unit"
    tests: str = "[]"  # JSON: [{"id","name","code"}]
    last_result: str = "{}"  # JSON: last sandbox result (real execution only)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class EvaluationRun(SQLModel, table=True):
    """A real evaluation harness run (model inference + sandbox execution)."""

    id: str = Field(primary_key=True)
    repo: str = Field(default="", index=True)
    model: str
    dataset: str = ""
    metrics: str = "{}"  # JSON: measured metrics only
    ablations: str = "{}"  # JSON: empty unless controlled experiments were run
    created_at: datetime = Field(default_factory=utcnow)
