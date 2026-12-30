"""Automated CI debugging helpers (imp.md DevOps §4).

Turns a failed GitHub Actions run into a real Debugging-agent diagnosis: the
failing jobs/steps and the error lines from their logs are gathered from the
live GitHub API and handed to the Debugging agent, whose prompt asks for a root
cause and a minimal patch. Nothing here is mocked — the caller surfaces GitHub
or model failures as-is.

This module holds only pure shaping logic (no I/O, no DB) so it is unit
testable; ``api/ci.py`` performs the GitHub fetch, model call and persistence.
"""

from __future__ import annotations

THREAD_PREFIX = "ci-debug"

# A job/step in one of these terminal states counts as a failure.
FAIL_CONCLUSIONS = {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}

# Markers GitHub puts in log output at/near the failing line.
_ERROR_MARKERS = (
    "##[error]",
    "error:",
    " error ",
    "failed",
    "failure",
    "exception",
    "traceback",
    "fatal:",
    "npm err",
    "cannot find",
    "not found",
    "permission denied",
)

_MAX_LOG_LINES = 60


def thread_for(repo: str, run_id: str | int) -> str:
    """Stable thread id so a run's diagnosis is persisted and re-readable."""
    return f"{THREAD_PREFIX}:{repo}#{run_id}"


def failed_steps(jobs: list[dict]) -> list[dict]:
    """Failing steps across the run's jobs, in execution order."""
    out: list[dict] = []
    for job in jobs or []:
        steps = job.get("steps") or []
        for step in steps:
            if step.get("conclusion") in FAIL_CONCLUSIONS:
                out.append(
                    {
                        "jobId": job.get("id"),
                        "jobName": job.get("name", "job"),
                        "stepName": step.get("name", "step"),
                        "conclusion": step.get("conclusion"),
                    }
                )
        if not steps and job.get("conclusion") in FAIL_CONCLUSIONS:
            out.append(
                {
                    "jobId": job.get("id"),
                    "jobName": job.get("name", "job"),
                    "stepName": job.get("name", "job"),
                    "conclusion": job.get("conclusion"),
                }
            )
    return out


def _strip_timestamp(line: str) -> str:
    """GitHub log lines are ``2026-…Z message`` — drop the leading timestamp."""
    head, sep, tail = line.partition(" ")
    if sep and head.endswith("Z") and "T" in head:
        return tail.strip()
    return line


def error_lines(log_text: str, limit: int = _MAX_LOG_LINES) -> list[str]:
    """The interesting tail of a job log: error lines, or the last lines otherwise."""
    lines = [ln for ln in (log_text or "").splitlines() if ln.strip()]
    if not lines:
        return []
    errors = [ln for ln in lines if any(m in ln.lower() for m in _ERROR_MARKERS)]
    picked = errors[-limit:] if errors else lines[-limit:]
    return [_strip_timestamp(ln) for ln in picked]


def build_context(
    repo: str,
    *,
    run_id: str,
    run_name: str,
    branch: str,
    sha: str,
    failed: list[dict],
    logs: list[dict],
) -> str:
    """A compact, human-readable failure report for the model prompt."""
    sections = [
        f"Repository: {repo}",
        f"Workflow: {run_name}",
        f"Run: {run_id}  Branch: {branch}  Commit: {sha}",
    ]
    if failed:
        steps = "\n".join(f"- {s['jobName']} / {s['stepName']}" for s in failed)
        sections.append(f"Failing steps ({len(failed)}):\n{steps}")
    else:
        sections.append("Failing steps: none reported at step granularity (job-level failure).")
    for entry in logs:
        lines = entry.get("lines") or []
        if not lines:
            continue
        sections.append(f"Log excerpt — job `{entry.get('job')}`:\n" + "\n".join(lines))
    return "\n\n".join(sections)


def build_messages(
    repo: str,
    *,
    run_id: str,
    run_name: str,
    branch: str,
    sha: str,
    failed: list[dict],
    logs: list[dict],
) -> list[dict]:
    """System + user messages handed to the Debugging agent."""
    from agents import debug

    system = (
        f"{debug.SYSTEM_PROMPT}\n\n"
        "You were invoked automatically because a CI run failed. Respond with, in order: "
        "(1) a one-line root cause, (2) the evidence you used from the log, and "
        "(3) a minimal fix shown as a fenced diff. Be concrete and reference the real "
        "job/step names. Do not speculate beyond the provided log."
    )
    user = (
        f"A GitHub Actions run failed. Diagnose it and propose a fix.\n\n"
        f"{build_context(repo, run_id=run_id, run_name=run_name, branch=branch, sha=sha, failed=failed, logs=logs)}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
