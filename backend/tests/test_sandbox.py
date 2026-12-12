"""Unit tests for the docker sandbox helpers (parsers + simulation fallback)."""

from __future__ import annotations

import asyncio

from security import sandbox


def test_parse_pytest_summary():
    assert sandbox._parse_pytest("3 passed, 1 failed in 0.42s") == (3, 1)
    assert sandbox._parse_pytest("5 passed in 1.2s") == (5, 0)
    assert sandbox._parse_pytest("2 failed in 0.1s") == (0, 2)
    assert sandbox._parse_pytest("no summary here") is None


def test_parse_coverage_total():
    output = "Name    Stmts Miss Cover\nTOTAL     100    13    87%\n"
    assert sandbox._parse_coverage(output) == 0.87
    assert sandbox._parse_coverage("no total line") is None


def test_simulate_is_flagged_not_sandboxed():
    result = sandbox._simulate("def test_x():\n    assert 1 == 1\n")
    assert result["sandboxed"] is False
    assert result["passed"] >= 1
    assert 0.0 < result["coverage"] <= 0.98


async def test_run_dispatches_apply_patch():
    result = await sandbox.run("apply_patch", {"path": "a.py", "patch": "diff body"})
    assert result["applied"] is True
    assert len(result["sha"]) == 12


async def test_apply_patch_is_deterministic():
    first = await sandbox.apply_patch("a.py", "p")
    second = await sandbox.apply_patch("a.py", "p")
    assert first["sha"] == second["sha"]


async def test_run_test_file_without_docker(monkeypatch):
    monkeypatch.setattr("security.sandbox.docker_available", lambda: False)
    queue: asyncio.Queue = asyncio.Queue()
    result = await sandbox.run_test_file("def test_a():\n    assert 1\n", queue=queue)
    assert result["sandboxed"] is False
    # A sentinel None marks the end of the stream.
    assert queue.get_nowait() is None


def test_docker_available_returns_bool():
    assert isinstance(sandbox.docker_available(), bool)
