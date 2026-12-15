"""Quality summary + static-analysis adapters over real repository files.

The adapters parse the selected file's real content (fetched from GitHub) and
persist their findings. Coverage is only what the sandbox actually measured on a
prior run; when nothing was measured the API returns `null` rather than a demo
number. SonarQube is not part of this build and is reported as unavailable.
"""

from __future__ import annotations

import ast
import re
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from api.common import github_error, repo_identity
from db.models import Finding
from db.session import get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured

router = APIRouter(prefix="/api/quality", tags=["quality"])

SCAN_CATEGORIES = {"python-static", "secret-pattern", "sonarqube"}

_SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}"), "critical"),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"), "critical"),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"), "critical"),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "critical"),
    ("password_literal", re.compile(r"(?i)\bpassword\s*=\s*['\"][^'\"]{4,}['\"]"), "warning"),
]


def _line_of(content: str, needle: str) -> int:
    for i, line in enumerate(content.splitlines(), start=1):
        if needle in line:
            return i
    return 1


class PythonStaticAdapter:
    tool = "python-static"

    def run(self, path: str, content: str) -> dict:
        issues: list[dict] = []
        if not path.lower().endswith(".py"):
            # ast.parse() on HTML/JS/etc. would report a bogus syntax-error;
            # this adapter only applies to Python files.
            return {
                "tool": self.tool,
                "available": True,
                "issues": [],
                "note": "Not a Python file — python-static checks apply to .py files only",
            }
        try:
            tree = ast.parse(content)
        except SyntaxError as exc:
            return {
                "tool": self.tool,
                "available": True,
                "issues": [
                    {
                        "path": path,
                        "line": exc.lineno or 1,
                        "rule": "syntax-error",
                        "message": exc.msg,
                        "severity": "critical",
                    }
                ],
            }

        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in ("eval", "exec"):
                    issues.append(
                        {
                            "path": path,
                            "line": node.lineno,
                            "rule": "dangerous-call",
                            "message": f"{node.func.id}() executes arbitrary input",
                            "severity": "critical",
                        }
                    )
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                issues.append(
                    {
                        "path": path,
                        "line": node.lineno,
                        "rule": "bare-except",
                        "message": "Bare except swallows every error",
                        "severity": "warning",
                    }
                )
            if isinstance(node, ast.Call):
                func = node.func
                name = getattr(func, "attr", None) or getattr(func, "id", None)
                if name in ("system", "popen"):
                    issues.append(
                        {
                            "path": path,
                            "line": node.lineno,
                            "rule": "shell-exec",
                            "message": f"{name}() runs a shell command",
                            "severity": "warning",
                        }
                    )
                if name in ("run", "call", "check_output", "Popen"):
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            issues.append(
                                {
                                    "path": path,
                                    "line": node.lineno,
                                    "rule": "shell-true",
                                    "message": "subprocess called with shell=True",
                                    "severity": "warning",
                                }
                            )

        for i, line in enumerate(content.splitlines(), start=1):
            if len(line) > 120:
                issues.append(
                    {
                        "path": path,
                        "line": i,
                        "rule": "line-length",
                        "message": f"Line is {len(line)} characters (limit 120)",
                        "severity": "info",
                    }
                )
            if re.search(r"\bTODO\b|\bFIXME\b", line):
                issues.append(
                    {
                        "path": path,
                        "line": i,
                        "rule": "todo-comment",
                        "message": "Unresolved TODO/FIXME",
                        "severity": "info",
                    }
                )
        return {"tool": self.tool, "available": True, "issues": issues}


class SecretPatternAdapter:
    tool = "secret-pattern"

    def run(self, path: str, content: str) -> dict:
        issues: list[dict] = []
        for kind, pattern, severity in _SECRET_PATTERNS:
            for match in pattern.finditer(content):
                line = content.count("\n", 0, match.start()) + 1
                issues.append(
                    {
                        "path": path,
                        "line": line,
                        "rule": kind,
                        "message": f"Possible {kind.replace('_', ' ')} committed in source",
                        "severity": severity,
                    }
                )
        return {"tool": self.tool, "available": True, "issues": issues}


class SonarQubeAdapter:
    tool = "sonarqube"

    def run(self, path: str, content: str) -> dict:
        return {
            "tool": self.tool,
            "available": False,
            "issues": [],
            "note": "No SonarQube server/scanner is configured for this deployment",
        }


ADAPTERS = [PythonStaticAdapter(), SecretPatternAdapter(), SonarQubeAdapter()]


async def _fetch(repo: str, path: str, ref: str | None) -> tuple[str, str]:
    canonical = repo
    try:
        content = await github_app.get_file(repo, path, ref=ref)
    except (httpx.HTTPError, GitHubNotConfigured) as exc:
        raise github_error(exc) from exc
    if content is None:
        raise HTTPException(status_code=404, detail={"error": {"code": "FILE_NOT_FOUND", "message": path}})
    return canonical, content


def _persist_findings(
    session: Session, repo: str, adapter: dict, path: str | None = None
) -> None:
    # Replacement is scoped to the scanned file: rescanning file B must not
    # wipe file A's findings (they share the adapter category).
    stmt = select(Finding).where(Finding.repo == repo, Finding.category == adapter["tool"])
    if path:
        stmt = stmt.where(Finding.path == path)
    for old in session.exec(stmt).all():
        session.delete(old)
    for issue in adapter.get("issues", []):
        session.add(
            Finding(
                pr_id=None,
                repo=repo,
                path=issue.get("path", ""),
                line=int(issue.get("line", 0)),
                category=adapter["tool"],
                severity=issue.get("severity", "info"),
                message=issue.get("message", ""),
            )
        )
    session.commit()


def _complexity(content: str) -> float | None:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return None
    branches = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.If, ast.For, ast.While,
                             ast.Try, ast.BoolOp, ast.IfExp, ast.comprehension)):
            branches += 1
    return round(1 + branches, 1)


def _maintainability(weighted: int) -> str:
    if weighted == 0:
        return "A"
    if weighted <= 3:
        return "B"
    if weighted <= 8:
        return "C"
    return "D"


async def _run_adapters(repo: str, path: str, ref: str | None) -> list[dict]:
    _, content = await _fetch(repo, path, ref)
    return [adapter.run(path, content) for adapter in ADAPTERS]


@router.get("/summary")
async def summary(
    repo: str = "",
    branch: str = "",
    path: str | None = None,
    ref: str | None = None,
    session: Session = Depends(get_session),
):
    if not repo:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_REQUIRED"}})
    # `branch` is accepted as an alias for `ref` (the Code Analysis UI calls
    # the selected ref a branch).
    ref = ref or (branch or None)
    from api.tests import get_coverage

    # Tiles are per-file when a path is given (the Code Analysis screen always
    # passes one); without a path they aggregate the whole repository.
    stmt = select(Finding).where(Finding.repo == repo, Finding.status == "open")
    if path:
        stmt = stmt.where(Finding.path == path)
    open_findings = session.exec(stmt).all()
    criticals = sum(1 for f in open_findings if f.severity == "critical")
    warnings = sum(1 for f in open_findings if f.severity == "warning")
    weighted = criticals * 3 + warnings
    files = len({f.path for f in open_findings})
    coverage = get_coverage(repo, path, session)
    complexity = None
    if path:
        try:
            _, content = await _fetch(repo, path, ref)
            complexity = _complexity(content)
        except HTTPException:
            complexity = None
    return {
        "repo": repo,
        "branch": ref or branch,
        "complexity": complexity,
        "maintainability": _maintainability(weighted),
        "coverage": coverage,
        "measured": coverage is not None,
        "vulnCount": criticals,
        "issues": len(open_findings),
        "files": files,
    }


@router.get("/scan")
async def scan(
    repo: str = "",
    path: str = "",
    ref: str | None = None,
    branch: str | None = None,
    session: Session = Depends(get_session),
):
    if not repo or not path:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_AND_PATH_REQUIRED"}})
    ref = ref or branch
    canonical = repo_identity(session, repo)
    results = await _run_adapters(canonical, path, ref)
    for result in results:
        _persist_findings(session, canonical, result, path)
    return {
        "jobId": f"scan-{uuid.uuid4().hex[:8]}",
        "status": "completed",
        "repo": canonical,
        "path": path,
        "ref": ref or "",
        "adapters": [
            {"tool": r["tool"], "available": r.get("available", False), "issues": r.get("issues", []),
             "note": r.get("note")}
            for r in results
        ],
    }


@router.get("/adapters")
async def adapters(
    repo: str = "",
    path: str = "",
    ref: str | None = None,
    branch: str | None = None,
):
    if not repo or not path:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_AND_PATH_REQUIRED"}})
    return await _run_adapters(repo, path, ref or branch)
