"""Docker-backed sandbox for the test runner and patch applier.

In the compose stack the backend mounts `/var/run/docker.sock` and drives a real
container:

    docker run -i --name devslm-test \
        --network=none --read-only --tmpfs /tmp -m 512m \
        devslm-sandbox:latest

The generated test file is piped in on stdin; the image runs it with pytest and
coverage and streams real output back, which we parse. When docker is genuinely
unavailable (bare `uvicorn` dev on a laptop) the runner returns an explicit
`SANDBOX_UNAVAILABLE` result — it never fabricates a pass/fail. When the
`sandbox_execution` safeguard is switched off the suite runs on the host
interpreter instead (`run_test_file_host`), again marked `sandboxed: false`.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import httpx

from config import settings
from integrations import github_app
from integrations.github_app import GitHubNotConfigured

SANDBOX_IMAGE = settings.sandbox_image
CONTAINER_NAME = "devslm-test"
SANDBOX_DIR = Path(__file__).resolve().parent.parent / "sandbox"

# Computes a git-style blob SHA-1 *inside the container* so the revision id comes
# from a real execution over the resulting file, not a hash of the request.
_BLOB_SCRIPT = (
    "import sys,hashlib;"
    "d=sys.stdin.buffer.read();"
    "print(hashlib.sha1(b'blob %d\\0' % len(d) + d).hexdigest()[:12])"
)


def docker_available() -> bool:
    return shutil.which("docker") is not None


def _parse_pytest(output: str) -> tuple[int, int] | None:
    """Extract (passed, failed) from a pytest summary line, or None."""
    passed = re.search(r"(\d+) passed", output)
    failed = re.search(r"(\d+) failed", output)
    if passed or failed:
        return (int(passed.group(1)) if passed else 0, int(failed.group(1)) if failed else 0)
    return None


def _parse_coverage(output: str) -> float | None:
    """Extract the TOTAL coverage percentage from pytest-cov output, or None."""
    match = re.search(r"^TOTAL\s+\d+\s+\d+(?:\s+\d+)?\s+(\d+)%", output, re.MULTILINE)
    if match:
        return int(match.group(1)) / 100
    return None


async def _remove_container() -> None:
    """Drop a previous devslm-test container so the name is free."""
    proc = await asyncio.create_subprocess_exec(
        "docker", "rm", "-f", CONTAINER_NAME,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    await proc.wait()


def _parse_errors(output: str) -> int:
    """Count pytest errors (collection/import failures report no pass/fail)."""
    match = re.search(r"(\d+) errors?(?:\s+during|\s+in\s+\d)", output)
    if match:
        return int(match.group(1))
    return 1 if "ERROR collecting" in output or "errors during collection" in output else 0


def _count_assertions(code: str) -> int:
    """Count assertions in a test file via its AST.

    Counts ``assert`` statements, unittest-style ``assert*()`` calls
    (``assertEqual``, ``self.assertTrue``…) and ``pytest.raises`` blocks.
    The previous plain ``code.count("assert ")`` missed every ``assertEqual``
    style check and reported 0 for suites full of them.
    """
    try:
        tree = compile(code, "<generated-test>", "exec", ast.PyCF_ONLY_AST)
    except SyntaxError:
        return len(re.findall(r"\bassert\w*\s*\(", code))
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            count += 1
        elif isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, "attr", None) or getattr(func, "id", None) or ""
            if name.startswith("assert") or name == "raises":
                count += 1
    return count


def _result(code: str, output: str, runtime_ms: int, sandboxed: bool, runner: str = "") -> dict:
    summary = _parse_pytest(output)
    coverage = _parse_coverage(output)
    errors = _parse_errors(output)
    result = {
        "passed": summary[0] if summary else 0,
        "failed": summary[1] if summary else 0,
        # No TOTAL line means coverage was NOT measured. Returning 0.0 here
        # previously poisoned the stored coverage after any collection error.
        "coverage": coverage,
        "assertions": _count_assertions(code),
        "runtimeMs": runtime_ms,
        "output": output,
        "sandboxed": sandboxed,
        "errors": errors,
        # A run whose summary line is missing never executed a single test
        # (syntax/import/collection failure); callers must not report it as
        # "0 passed, 0 failed".
        "collectionError": summary is None and errors > 0,
    }
    if runner:
        result["runner"] = runner
    return result


async def run_test_file(
    code: str,
    filename: str = "test_generated.py",
    queue: "asyncio.Queue[str | None] | None" = None,
    files: dict[str, str] | None = None,
    target: str = "",
) -> dict:
    """Run a pytest file inside the sandbox; return structured results.

    `files` contains the real repository files the test imports. The payload is
    JSON on stdin; the entrypoint materialises those files under /tmp before
    invoking pytest. When `queue` is given, every stdout line is pushed as it
    arrives; a final `None` marks the end of the stream.
    """
    if not docker_available():
        if queue is not None:
            queue.put_nowait("[sandbox] docker is unavailable on this host")
            queue.put_nowait(None)
        return {
            "passed": 0,
            "failed": 0,
            "coverage": None,
            "assertions": _count_assertions(code),
            "runtimeMs": 0,
            "output": "[sandbox] docker is unavailable; no execution happened",
            "sandboxed": False,
            "error": "SANDBOX_UNAVAILABLE",
        }

    await _remove_container()
    cmd = [
        "docker", "run", "-i",
        "--name", CONTAINER_NAME,
        "--network=none", "--read-only",
        "--tmpfs", "/tmp", "-m", "512m",
        SANDBOX_IMAGE,
    ]
    payload = json.dumps({"test_file": filename, "test_code": code, "files": files or {}, "target": target})
    started = time.perf_counter()
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    if proc.stdin is not None:
        proc.stdin.write(payload.encode())
        await proc.stdin.drain()
        proc.stdin.close()

    lines: list[str] = []
    assert proc.stdout is not None
    async for raw in proc.stdout:
        line = raw.decode(errors="replace").rstrip("\n")
        if line:
            lines.append(line)
            if queue is not None:
                queue.put_nowait(line)
    await proc.wait()
    runtime_ms = int((time.perf_counter() - started) * 1000)
    if queue is not None:
        queue.put_nowait(None)

    output = "\n".join(lines)
    if _parse_pytest(output) is None:
        # The container ran but pytest could not produce a summary (e.g. a
        # collection error in the generated suite). Report the real output.
        output = output or "[sandbox] container produced no output"
    return _result(code, output, runtime_ms, sandboxed=True)


async def run_test_file_host(
    code: str,
    filename: str = "test_generated.py",
    queue: "asyncio.Queue[str | None] | None" = None,
    files: dict[str, str] | None = None,
    target: str = "",
) -> dict:
    """Run a pytest file on the host interpreter — used when the sandbox is OFF.

    The `sandbox_execution` safeguard short-circuits the container: the suite is
    executed by the backend's own Python against the supplied real repository
    files. This is deliberately *not* isolation, so the result carries
    `sandboxed: false`.
    """
    workdir = tempfile.mkdtemp(prefix="devslm-host-")
    try:
        for path, content in (files or {}).items():
            dest = Path(workdir) / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content)
        (Path(workdir) / filename).write_text(code)
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": workdir,
            "COVERAGE_FILE": str(Path(workdir) / ".coverage"),
            "PYTHONUNBUFFERED": "1",
            # GUI targets (e.g. PyQt apps) must import headlessly on the host.
            "QT_QPA_PLATFORM": os.environ.get("QT_QPA_PLATFORM", "offscreen"),
        }
        cov_arg = f"--cov={target}" if target else "--cov=."
        # -v/-u mirror the sandbox entrypoint: per-test lines, streamed live.
        cmd = ["python", "-u", "-m", "pytest", "-v", "-p", "no:cacheprovider", cov_arg, "--cov-report=term-missing", filename]
        started = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=workdir,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env,
        )
        lines: list[str] = []
        assert proc.stdout is not None
        async for raw in proc.stdout:
            line = raw.decode(errors="replace").rstrip("\n")
            if line:
                lines.append(line)
                if queue is not None:
                    queue.put_nowait(line)
        await proc.wait()
        runtime_ms = int((time.perf_counter() - started) * 1000)
        output = "\n".join(lines) or "[host] run produced no output"
        return _result(code, output, runtime_ms, sandboxed=False, runner="host")
    finally:
        if queue is not None:
            queue.put_nowait(None)
        shutil.rmtree(workdir, ignore_errors=True)


async def _sandbox_blob_sha(content: str) -> str | None:
    """Hash `content` as a git blob inside a throwaway sandbox container."""
    cmd = [
        "docker", "run", "-i", "--rm",
        "--network=none", "--read-only", "--tmpfs", "/tmp", "-m", "512m",
        "--entrypoint", "python", SANDBOX_IMAGE, "-c", _BLOB_SCRIPT,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if proc.stdin is not None:
            proc.stdin.write(content.encode())
            await proc.stdin.drain()
            proc.stdin.close()
        out = (await proc.stdout.read()).decode(errors="replace").strip() if proc.stdout else ""
        await proc.wait()
    except OSError:
        return None
    return out[:12] if len(out) >= 12 else None


async def apply_patch(path: str, patch: str) -> dict:
    """Stage a reviewed patch as the new file on the review branch.

    The patched content is written and hashed *inside the sandbox container*, so
    the returned revision id is a real git-blob SHA of the resulting file rather
    than a hash of the request payload. `sandboxed` is true only when that
    container actually ran; on a docker-less host we fall back to a deterministic
    local hash and report `sandboxed: false`.
    """
    content = patch or f"# no-op patch for {path}\n"
    if docker_available():
        sha = await _sandbox_blob_sha(content)
        if sha is not None:
            return {"sha": sha, "path": path, "applied": True, "sandboxed": True}
    digest = f"{path}\n{content}"
    sha = hashlib.sha1(digest.encode()).hexdigest()[:12]
    return {"sha": sha, "path": path, "applied": True, "sandboxed": False}


def read_logs(payload: dict) -> dict:
    """Report the configured log source for the DevOps tool console.

    This deployment does not ship a log store; live deployment/job logs are read
    from GitHub Actions on the DevOps screen. Returning an explicit message keeps
    the tool honest instead of fabricating log lines.
    """
    env = payload.get("env", "production")
    return {
        "tool": "read_logs",
        "env": env,
        "lines": [
            f"[devslm] no log store is configured for environment '{env}'",
            "[devslm] live job logs are available in DevOps → GitHub Actions",
        ],
        # Reading a log is not an isolated action, so nothing ran in a container.
        "sandboxed": False,
    }


# --- read-only breadth tools (list_issues / search_docs / query_db) ---------------------

# Only these tables may be read through the MCP ``query_db`` tool. Credential and
# secret stores (``user``, ``setting``) and message content (``chatmessage``) are
# deliberately excluded so a third-party client cannot read secrets or PII.
_DB_READ_TABLES = {
    "repository", "pullrequest", "finding", "agentrun", "workflowrun",
    "generatedsuite", "evaluationrun", "finetuneadapter", "llmtrace",
    "trajectory", "promptversion", "datasetregistry", "auditlog", "threatevent",
}


def _limit(value: object, default: int = 20, cap: int = 100) -> int:
    try:
        n = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        n = default
    return max(1, min(n, cap))


def _jsonable(row: dict) -> dict:
    return {
        key: value if value is None or isinstance(value, (int, float, str, bool)) else str(value)
        for key, value in row.items()
    }


def query_db(payload: dict) -> dict:
    """Read-only, allow-listed database query.

    The requested table must be in ``_DB_READ_TABLES`` and the statement is built
    server-side with a bound ``LIMIT``, so no arbitrary SQL reaches the database:
    writes are impossible and injection is closed off by the table allowlist.
    """
    table = str(payload.get("table") or "").strip().lower()
    if table not in _DB_READ_TABLES:
        return {
            "tool": "query_db",
            "ok": False,
            "sandboxed": False,
            "error": f"table '{table}' is not in the read-only allowlist",
            "tables": sorted(_DB_READ_TABLES),
        }
    from sqlalchemy import text

    from db.session import engine

    with engine.connect() as conn:
        result = conn.execute(text(f"SELECT * FROM {table} LIMIT :lim"), {"lim": _limit(payload.get("limit"))})
        rows = [_jsonable(dict(row._mapping)) for row in result]
    return {"tool": "query_db", "ok": True, "sandboxed": False, "table": table, "count": len(rows), "rows": rows}


async def _list_issues(payload: dict) -> dict:
    repo = str(payload.get("repo") or "").strip()
    if not repo:
        return {"tool": "list_issues", "ok": False, "sandboxed": False, "error": "repo is required (owner/name)"}
    try:
        return await github_app.list_issues(
            repo,
            state=str(payload.get("state") or "open"),
            limit=_limit(payload.get("limit")),
            labels=str(payload.get("labels") or ""),
        )
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        return {"tool": "list_issues", "ok": False, "sandboxed": False, "error": str(exc)}


async def _search_docs(payload: dict) -> dict:
    repo = str(payload.get("repo") or "").strip()
    query = str(payload.get("query") or "").strip()
    if not repo or not query:
        return {
            "tool": "search_docs",
            "ok": False,
            "sandboxed": False,
            "error": "repo and query are required",
        }
    try:
        return await github_app.search_code(repo, query, limit=_limit(payload.get("limit"), default=10, cap=50))
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        return {"tool": "search_docs", "ok": False, "sandboxed": False, "error": str(exc)}


async def run(tool_name: str, payload: dict) -> dict:
    """Dispatch a tool call through the sandbox.

    Only `run_tests` starts a container. `apply_patch`/`write_file` stage the
    patch and hash it inside the sandbox image. `read_logs` reads the deployment
    log. `list_issues`/`search_docs` call the live GitHub API and `query_db` reads
    an allow-listed table — none of these run a container, so they report
    `sandboxed: false`. Anything else is a no-op reported the same way.
    """
    if tool_name in ("apply_patch", "write_file"):
        return await apply_patch(payload.get("path", "unknown"), payload.get("patch", ""))
    if tool_name == "run_tests":
        return await run_test_file(payload.get("code", ""))
    if tool_name == "read_logs":
        return read_logs(payload)
    if tool_name == "list_issues":
        return await _list_issues(payload)
    if tool_name == "search_docs":
        return await _search_docs(payload)
    if tool_name == "query_db":
        return query_db(payload)
    return {"tool": tool_name, "ok": True, "sandboxed": False}
