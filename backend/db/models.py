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


class FineTuneAdapter(SQLModel, table=True):
    """A registered fine-tuned adapter (trained externally on Google Colab).

    Training happens off-app (no local GPU); this row is the app-side registry
    that records what was produced and how, so the served tag is reproducible.
    ``params`` holds the JSON hyperparameters from the Colab run.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    tag: str = Field(index=True, unique=True)  # served inference tag, e.g. slm-qwen15-sft-v3:q4_k_m
    base_model: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    method: str = "qlora"  # qlora | lora | full
    dataset: str = ""
    quant: str = "q4_k_m"
    params: str = "{}"  # JSON hyperparameters
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Trajectory(SQLModel, table=True):
    """A persisted agent-workflow trajectory (LLMOps).

    Records the ordered node/tool steps a multi-agent run actually took, the
    token/cost usage charged against its autonomy budget, and why it stopped —
    the audit trail behind the LLMOps dashboard.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    thread_id: str = Field(index=True)
    repo: str = ""
    pr_number: Optional[int] = None
    status: str = "running"  # running | done | error | stopped
    stopped_reason: str = ""
    iterations: int = 0
    tokens: int = 0
    cost_usd: float = 0.0
    steps: str = "[]"  # JSON: [{"node","tool","tokens","latencyMs","summary"}]
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class PromptVersion(SQLModel, table=True):
    """A versioned prompt in the LLMOps prompt registry.

    ``name`` is the logical prompt (e.g. ``code-review.system``); each row is one
    immutable version of it, identified by a content hash so a change is always
    traceable to an exact prompt text regardless of edits.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    version: int = 1
    hash: str = ""
    content: str = ""
    label: str = ""  # production | candidate | archived
    notes: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class DatasetRegistry(SQLModel, table=True):
    """A registered dataset in the LLMOps dataset registry.

    Records which SE tasks a dataset covers and its provenance so every
    evaluation run can be tied back to a versioned, described corpus.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    tasks: str = "[]"  # JSON list of task names
    source: str = ""
    rows: int = 0
    split: str = "test"
    description: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ReviewRun(SQLModel, table=True):
    """One persisted AI code-review pass.

    The ``analyze`` pipeline replaces ``Finding`` rows in place, so without this
    table a prior review could not be revisited. Each row is an immutable record
    of a single review — its target, model, measured token/latency cost and
    finding counts — that the history panel reads back without re-running
    inference.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    repo: str = Field(index=True)
    pr_number: Optional[int] = None
    path: str = ""
    ref: str = ""
    model: str = ""
    status: str = "done"  # done | error
    findings: int = 0
    critical: int = 0
    warning: int = 0
    info: int = 0
    tokens_used: int = 0
    duration_ms: int = 0
    error: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ScanRun(SQLModel, table=True):
    """One persisted code-quality or security scan (``kind`` = quality | security).

    Scans return an ephemeral job id and overwrite their findings, so this row
    keeps the measured outcome (files scanned, finding counts, adapters used)
    for later review without re-scanning.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True)  # quality | security
    repo: str = Field(index=True)
    path: str = ""
    ref: str = ""
    files_scanned: int = 0
    findings: int = 0
    critical: int = 0
    warning: int = 0
    info: int = 0
    tools: str = "[]"  # JSON: [{"tool","available","issues"}]
    duration_ms: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class DeploymentRecord(SQLModel, table=True):
    """Append-only deployment log of real GitHub deployments.

    ``Environment`` only tracks current state; this keeps the promotion/rollback
    history (outcome, ref, version, detail) so the DevOps screen can show what
    happened and when.
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    repo: str = Field(index=True)
    environment: str = Field(index=True)
    action: str = "promote"  # promote | rollback
    ref: str = ""
    version: str = ""
    status: str = "deployed"  # deployed | failed
    actor: str = ""
    detail: str = ""
    created_at: datetime = Field(default_factory=utcnow)
