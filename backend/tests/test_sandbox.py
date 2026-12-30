"""Unit tests for the docker sandbox helpers (parsers + unavailable fallback)."""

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


def test_result_collection_error_is_not_zero_zero():
    output = "ERROR collecting test_x.py\nSyntaxError: unterminated string literal\n1 error in 0.4s\n"
    result = sandbox._result("def test_a():\n    assert 1\n", output, 10, sandboxed=True)
    assert result["passed"] == 0 and result["failed"] == 0
    assert result["collectionError"] is True
    assert result["errors"] >= 1
    # No TOTAL line => coverage not measured, must be None (not a fake 0.0).
    assert result["coverage"] is None


def test_result_normal_run_reports_coverage():
    output = "2 passed in 0.1s\nTOTAL     10    1    90%\n"
    result = sandbox._result("def test_a():\n    assert 1\n", output, 10, sandboxed=True)
    assert result["passed"] == 2
    assert result["collectionError"] is False
    assert result["coverage"] == 0.9


async def test_run_dispatches_apply_patch():
    result = await sandbox.run("apply_patch", {"path": "a.py", "patch": "diff body"})
    assert result["applied"] is True
    assert len(result["sha"]) == 12


async def test_apply_patch_is_deterministic_when_docker_absent(monkeypatch):
    monkeypatch.setattr("security.sandbox.docker_available", lambda: False)
    first = await sandbox.apply_patch("a.py", "p")
    second = await sandbox.apply_patch("a.py", "p")
    assert first["sha"] == second["sha"]


async def test_run_test_file_without_docker(monkeypatch):
    monkeypatch.setattr("security.sandbox.docker_available", lambda: False)
    queue: asyncio.Queue = asyncio.Queue()
    result = await sandbox.run_test_file("def test_a():\n    assert 1\n", queue=queue)
    assert result["sandboxed"] is False
    assert result["error"] == "SANDBOX_UNAVAILABLE"
    lines = []
    while not queue.empty():
        lines.append(queue.get_nowait())
    # The last item is the None sentinel that ends the stream.
    assert lines[-1] is None


def test_docker_available_returns_bool():
    assert isinstance(sandbox.docker_available(), bool)


# --- read-only breadth tools --------------------------------------------------------


def test_query_db_rejects_non_allowlisted_table():
    result = sandbox.query_db({"table": "user"})
    assert result["ok"] is False
    # Credential/secret tables are never offered as query targets.
    assert "user" not in result["tables"]
    assert "setting" not in result["tables"]


def test_query_db_reads_allowlisted_table():
    result = sandbox.query_db({"table": "finding", "limit": 5})
    assert result["ok"] is True
    assert result["table"] == "finding"
    assert isinstance(result["rows"], list)
    assert result["sandboxed"] is False


async def test_list_issues_requires_repo():
    result = await sandbox.run("list_issues", {})
    assert result["ok"] is False
    assert "repo" in result["error"]


async def test_search_docs_requires_query():
    result = await sandbox.run("search_docs", {"repo": "octo/demo"})
    assert result["ok"] is False
    assert "query" in result["error"]
