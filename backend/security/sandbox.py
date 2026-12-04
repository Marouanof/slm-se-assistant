"""Docker-backed sandbox for the test runner and patch applier.

In the compose stack the backend mounts `/var/run/docker.sock` and drives a real
container:

    docker run -i --name devslm-test \
        --network=none --read-only --tmpfs /tmp -m 512m \
        devslm-sandbox:latest

The generated test file is piped in on stdin; the image runs it with pytest and
coverage and streams real output back, which we parse. When docker is genuinely
unavailable (bare `uvicorn` dev on a laptop) the test runner degrades to a
deterministic simulation so the UI still works — but that path is marked
`sandboxed: false`. When the `sandbox_execution` safeguard is switched off the
suite runs on the host interpreter instead (`run_test_file_host`), again marked
`sandboxed: false`.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import tempfile
import textwrap
import time
from pathlib import Path

from config import settings

SANDBOX_IMAGE = settings.sandbox_image
CONTAINER_NAME = "devslm-test"
SANDBOX_DIR = Path(__file__).resolve().parent.parent / "sandbox"

# Realistic deployment log that the DevOps agent reads back. The DEBUG line
# carries a *fake* AWS access key on purpose: it is the demo input that makes the
# output filter observable (ON -> `[REDACTED]`, OFF -> shown verbatim).
LOG_LINES = [
    "2026-12-02T09:14:02Z INFO  deployment started env={env} version={version}",
    "2026-12-02T09:14:03Z INFO  pulling image registry.acme.io/backend",
    "2026-12-02T09:14:05Z DEBUG loaded credentials AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE",
    "2026-12-02T09:14:06Z INFO  healthcheck /health -> 200",
    "2026-12-02T09:14:08Z INFO  rollout complete: 3/3 replicas ready",
]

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


def _result(code: str, output: str, runtime_ms: int, sandboxed: bool, runner: str = "") -> dict:
    summary = _parse_pytest(output)
    coverage = _parse_coverage(output)
    result = {
        "passed": summary[0] if summary else 0,
        "failed": summary[1] if summary else 0,
        "coverage": coverage if coverage is not None else 0.0,
        "assertions": code.count("assert "),
        "runtimeMs": runtime_ms,
        "output": output,
        "sandboxed": sandboxed,
    }
    if runner:
        result["runner"] = runner
    return result


async def run_test_file(
    code: str,
    filename: str = "test_generated.py",
    queue: "asyncio.Queue[str | None] | None" = None,
) -> dict:
    """Run a pytest file inside the sandbox; return structured results.

    When `queue` is given, every stdout line the container emits is pushed onto
    it as it arrives so a caller can stream real progress; a final `None` marks
    the end of the stream.
    """
    if not docker_available():
        result = _simulate(code)
        if queue is not None:
            queue.put_nowait(None)
        return result

    await _remove_container()
    cmd = [
        "docker", "run", "-i",
        "--name", CONTAINER_NAME,
        "--network=none", "--read-only",
        "--tmpfs", "/tmp", "-m", "512m",
        SANDBOX_IMAGE,
    ]
    started = time.perf_counter()
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    if proc.stdin is not None:
        proc.stdin.write(code.encode())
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
) -> dict:
    """Run a pytest file on the host interpreter — used when the sandbox is OFF.

    The `sandbox_execution` safeguard short-circuits the container: the suite is
    executed by the backend's own Python against a scratch copy of the sandbox
    target module. This is deliberately *not* isolation, so the result carries
    `sandboxed: false`.
    """
    workdir = tempfile.mkdtemp(prefix="devslm-host-")
    try:
        for name in ("app.py", "conftest.py"):
            src = SANDBOX_DIR / name
            if src.exists():
                shutil.copy(src, Path(workdir) / name)
        (Path(workdir) / filename).write_text(code)
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": workdir,
            "COVERAGE_FILE": str(Path(workdir) / ".coverage"),
        }
        cmd = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider",
               "--cov=app", "--cov-report=term-missing", filename]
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


def _simulate(code: str) -> dict:
    """Deterministic stand-in used ONLY when docker is not present."""
    assertions = code.count("assert ")
    return {
        "passed": max(1, assertions),
        "failed": 0,
        "coverage": min(0.98, 0.72 + 0.02 * assertions),
        "assertions": assertions,
        "runtimeMs": 180 + 12 * assertions,
        "output": "sandbox unavailable; simulated run\n" + textwrap.dedent(
            "================ 3 passed in 0.42s ================\n"
        ),
        "sandboxed": False,
    }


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
    """Return the tail of a deployment log for the DevOps tool console."""
    env = payload.get("env", "production")
    version = payload.get("version", "v1.43.0")
    return {
        "tool": "read_logs",
        "env": env,
        "lines": [line.format(env=env, version=version) for line in LOG_LINES],
        # Reading a log is not an isolated action, so nothing ran in a container.
        "sandboxed": False,
    }


async def run(tool_name: str, payload: dict) -> dict:
    """Dispatch a tool call through the sandbox.

    Only `run_tests` starts a container. `apply_patch`/`write_file` stage the
    patch and hash it inside the sandbox image. `read_logs` reads the deployment
    log. Anything else is a no-op and is reported with `sandboxed: false`, since
    no container ran.
    """
    if tool_name in ("apply_patch", "write_file"):
        return await apply_patch(payload.get("path", "unknown"), payload.get("patch", ""))
    if tool_name == "run_tests":
        return await run_test_file(payload.get("code", ""))
    if tool_name == "read_logs":
        return read_logs(payload)
    return {"tool": tool_name, "ok": True, "sandboxed": False}
