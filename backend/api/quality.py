"""Quality summary + static-analysis adapters over real repository files.

The adapters parse the selected file's real content (fetched from GitHub) and
persist their findings. Coverage is only what the sandbox actually measured on a
prior run; when nothing was measured the API returns `null` rather than a demo
number. SonarQube is not part of this build and is reported as unavailable.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from api.common import github_error, repo_identity, severity_counts
from db.models import Finding, ScanRun, Setting
from db.session import get_session
from integrations import github_app
from integrations.github_app import GitHubNotConfigured

router = APIRouter(prefix="/api/quality", tags=["quality"])

SCAN_CATEGORIES = {"python-static", "secret-pattern", "sonarqube", "ruff", "semgrep", "supply-chain"}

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


_SECURITY_RULES = re.compile(r"^(?:S\d|F821|F811|E999)")


def _ruff_severity(code: str) -> str:
    """Map a ruff rule code to a finding severity (bands, not per-rule)."""
    if _SECURITY_RULES.match(code):
        return "critical"
    if code[:1] in ("E", "F", "W"):
        return "warning"
    return "info"


class RuffAdapter:
    """Real linter: runs ``ruff`` on the file content when it is installed.

    This is a genuine analyzer, not a heuristic — the findings are exactly what
    ruff reports. When ruff is not on PATH the adapter reports ``available:
    false`` so the UI never claims a clean lint it did not run.
    """

    tool = "ruff"

    def run(self, path: str, content: str) -> dict:
        if shutil.which("ruff") is None:
            return {
                "tool": self.tool,
                "available": False,
                "issues": [],
                "note": "ruff is not installed in this deployment",
            }
        if not path.lower().endswith(".py"):
            return {
                "tool": self.tool,
                "available": True,
                "issues": [],
                "note": "ruff checks apply to .py files only",
            }
        try:
            proc = subprocess.run(
                ["ruff", "check", "--output-format=json", "--stdin-filename", path, "-"],
                input=content, capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return {"tool": self.tool, "available": False, "issues": [], "note": f"ruff failed: {exc}"}
        try:
            diagnostics = json.loads(proc.stdout or "[]")
        except ValueError:
            return {"tool": self.tool, "available": False, "issues": [], "note": "ruff returned unparseable output"}
        issues = []
        for item in diagnostics if isinstance(diagnostics, list) else []:
            code = str(item.get("code") or "")
            location = item.get("location") or {}
            issues.append({
                "path": path,
                "line": int(location.get("row", 1)),
                "rule": code or "ruff",
                "message": str(item.get("message") or ""),
                "severity": _ruff_severity(code),
            })
        return {"tool": self.tool, "available": True, "issues": issues}


_SEMGREP_SEVERITY = {"ERROR": "critical", "WARNING": "warning", "INFO": "info"}


class SemgrepAdapter:
    """Real multi-language SAST engine: runs ``semgrep`` on the file content.

    semgrep is a genuine analyzer; the findings are exactly what its ruleset
    reports. The ruleset is taken from ``SEMGREP_CONFIG`` (default ``auto``).
    When semgrep is not on PATH — or the run fails/produces no parsable output —
    the adapter reports ``available: false`` so the UI never claims a scan it did
    not actually perform.
    """

    tool = "semgrep"

    def run(self, path: str, content: str) -> dict:
        if shutil.which("semgrep") is None:
            return {
                "tool": self.tool,
                "available": False,
                "issues": [],
                "note": "semgrep is not installed in this deployment",
            }
        config = os.environ.get("SEMGREP_CONFIG", "auto")
        suffix = Path(path).suffix or ".txt"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / f"scan{suffix}"
                target.write_text(content)
                proc = subprocess.run(
                    ["semgrep", "scan", "--json", "--quiet", "--config", config, str(target)],
                    capture_output=True, text=True, timeout=60,
                )
        except (OSError, subprocess.SubprocessError) as exc:
            return {"tool": self.tool, "available": False, "issues": [], "note": f"semgrep failed: {exc}"}
        try:
            payload = json.loads(proc.stdout or "{}")
        except ValueError:
            return {"tool": self.tool, "available": False, "issues": [], "note": "semgrep returned unparseable output"}
        results = payload.get("results")
        if not isinstance(results, list):
            errors = payload.get("errors") or []
            detail = "; ".join(str(e.get("message") or e.get("type")) for e in errors[:3])
            return {
                "tool": self.tool,
                "available": False,
                "issues": [],
                "note": f"semgrep produced no results: {detail or 'unknown error'}",
            }
        issues = []
        for item in results:
            extra = item.get("extra") or {}
            start = item.get("start") or {}
            issues.append({
                "path": path,
                "line": int(start.get("line", 1)),
                "rule": str(item.get("check_id") or "semgrep"),
                "message": str(extra.get("message") or ""),
                "severity": _SEMGREP_SEVERITY.get(str(extra.get("severity") or "INFO").upper(), "info"),
            })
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


def _manifest_kind(path: str) -> str | None:
    name = Path(path).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        return "requirements"
    if name == "pyproject.toml":
        return "pyproject"
    if name == "package.json":
        return "npm"
    if name in ("environment.yml", "environment.yaml"):
        return "conda"
    return None


_PIN_OPS = ("==", "~=", ">=", "<=", "!=", "===", "<", ">")


class SupplyChainAdapter:
    """Dependency-manifest scan: unpinned deps, insecure indexes, install hooks.

    Honest scope: without an online advisory database there is no CVE/typosquat
    lookup, so this reports structural supply-chain risks that are verifiable from
    the manifest text alone — never a fabricated vulnerability.
    """

    tool = "supply-chain"

    def run(self, path: str, content: str) -> dict:
        kind = _manifest_kind(path)
        if kind is None:
            return {
                "tool": self.tool,
                "available": True,
                "issues": [],
                "note": "Not a dependency manifest — supply-chain checks apply to requirements/pyproject/package.json/environment files",
            }
        issues: list[dict] = []
        if kind == "requirements":
            issues = self._requirements(path, content)
        elif kind == "npm":
            issues = self._npm(path, content)
        elif kind == "pyproject":
            issues = self._pyproject(path, content)
        elif kind == "conda":
            issues = self._conda(path, content)
        return {"tool": self.tool, "available": True, "issues": issues}

    def _issue(self, path: str, line: int, rule: str, message: str, severity: str) -> dict:
        return {"path": path, "line": line, "rule": rule, "message": message, "severity": severity}

    def _requirements(self, path: str, content: str) -> list[dict]:
        issues: list[dict] = []
        for i, raw in enumerate(content.splitlines(), start=1):
            line = raw.split("#", 1)[0].strip()
            if not line or line.startswith(("-r", "-e", "--", "git+")):
                continue
            if "http://" in line:
                issues.append(self._issue(path, i, "insecure-index",
                                          "Dependency resolved over plain HTTP (no integrity/transport security)", "critical"))
                continue
            if "@" in line:
                issues.append(self._issue(path, i, "unpinned-vcs",
                                          f"VCS/direct-URL dependency: {line[:80]}", "warning"))
                continue
            if not any(op in line for op in _PIN_OPS):
                issues.append(self._issue(path, i, "unpinned-dependency",
                                          f"Unpinned dependency '{line[:60]}' — pin a version for reproducible builds", "warning"))
        return issues

    def _npm(self, path: str, content: str) -> list[dict]:
        issues: list[dict] = []
        try:
            data = json.loads(content)
        except ValueError:
            return issues
        for section in ("dependencies", "devDependencies", "optionalDependencies"):
            for name, version in (data.get(section) or {}).items():
                v = str(version)
                if v in ("", "*", "latest") or v.startswith(("http://", "git+", "file:")):
                    line = _line_of(content, f'"{name}"')
                    issues.append(self._issue(path, line, "unpinned-dependency",
                                              f"Unpinned dependency {name}@{v or '*'} in {section}", "warning"))
        for hook in ("preinstall", "install", "postinstall", "prepare", "prepublish"):
            cmd = (data.get("scripts") or {}).get(hook)
            if cmd and re.search(r"(curl|wget|node\s+-e|(?:sh|bash)\s+-c|\|\s*(?:sh|bash))", str(cmd)):
                line = _line_of(content, f'"{hook}"')
                issues.append(self._issue(path, line, "install-hook",
                                          f"Install hook '{hook}' downloads or executes code: supply-chain risk", "critical"))
        return issues

    def _pyproject(self, path: str, content: str) -> list[dict]:
        issues: list[dict] = []
        for i, raw in enumerate(content.splitlines(), start=1):
            if re.search(r'^\s*[A-Za-z0-9_.-]+\s*=\s*["\'](\*|)["\']', raw):  # poetry: dep = "*"
                issues.append(self._issue(path, i, "unpinned-dependency",
                                          f"Unpinned dependency: {raw.strip()[:60]}", "warning"))
            if "http://" in raw:
                issues.append(self._issue(path, i, "insecure-index",
                                          "Dependency index/source over plain HTTP", "critical"))
        return issues

    def _conda(self, path: str, content: str) -> list[dict]:
        issues: list[dict] = []
        in_deps = False
        for i, raw in enumerate(content.splitlines(), start=1):
            if re.match(r"^\s*dependencies\s*:", raw):
                in_deps = True
                continue
            if in_deps and re.match(r"^\S", raw):  # left a block
                in_deps = False
            if in_deps and re.match(r"^\s*-\s+[A-Za-z0-9_.-]+\s*$", raw):
                issues.append(self._issue(path, i, "unpinned-dependency",
                                          f"Unpinned dependency: {raw.strip()[:60]}", "warning"))
        return issues


ADAPTERS = [
    PythonStaticAdapter(), RuffAdapter(), SemgrepAdapter(), SecretPatternAdapter(),
    SonarQubeAdapter(), SupplyChainAdapter(),
]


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


def _complexity_key(repo: str, path: str) -> str:
    return f"complexity::{repo}::{path}"


def set_complexity(repo: str, path: str, value: float, session: Session) -> None:
    """Persist a measured file complexity so the dashboard can aggregate it
    without re-fetching file content on every load."""
    key = _complexity_key(repo, path)
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=str(value)))
    else:
        row.value = str(value)
        session.add(row)
    session.commit()


async def _run_adapters(repo: str, path: str, ref: str | None) -> tuple[str, list[dict]]:
    _, content = await _fetch(repo, path, ref)
    return content, [adapter.run(path, content) for adapter in ADAPTERS]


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
    infos = sum(1 for f in open_findings if f.severity == "info")
    weighted = criticals * 3 + warnings
    # Technical-debt estimate: remediation minutes from real open findings
    # (critical 60m, warning 20m, info 5m). An explicit heuristic, not a scan result.
    debt_minutes = criticals * 60 + warnings * 20 + infos * 5
    files = len({f.path for f in open_findings})
    coverage = get_coverage(repo, path, session)
    complexity = None
    if path:
        try:
            _, content = await _fetch(repo, path, ref)
            complexity = _complexity(content)
            if complexity is not None:
                set_complexity(repo, path, complexity, session)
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
        "debtMinutes": debt_minutes,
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
    content, results = await _run_adapters(canonical, path, ref)
    measured = _complexity(content)
    if measured is not None:
        set_complexity(canonical, path, measured, session)
    for result in results:
        _persist_findings(session, canonical, result, path)
    issues = [issue for r in results for issue in r.get("issues", [])]
    counts = severity_counts(issues)
    _record_scan(session, "quality", canonical, path, ref or "", 1, results, counts)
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


def _scan_out(row: ScanRun) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "repo": row.repo,
        "path": row.path,
        "ref": row.ref,
        "filesScanned": row.files_scanned,
        "findings": row.findings,
        "critical": row.critical,
        "warning": row.warning,
        "info": row.info,
        "tools": json.loads(row.tools or "[]"),
        "durationMs": row.duration_ms,
        "createdAt": row.created_at.isoformat(),
    }


def _record_scan(
    session: Session,
    kind: str,
    repo: str,
    path: str,
    ref: str,
    files_scanned: int,
    results: list[dict],
    counts: dict,
) -> ScanRun:
    """Persist a scan outcome so it can be reviewed later without re-scanning."""
    row = ScanRun(
        kind=kind,
        repo=repo,
        path=path,
        ref=ref,
        files_scanned=files_scanned,
        findings=counts["critical"] + counts["warning"] + counts["info"],
        critical=counts["critical"],
        warning=counts["warning"],
        info=counts["info"],
        tools=json.dumps([
            {"tool": r["tool"], "available": r.get("available", False),
             "issues": len(r.get("issues", [])), "note": r.get("note")}
            for r in results
        ]),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.get("/scans")
def scans(
    repo: str = "",
    kind: str = "quality",
    limit: int = 30,
    session: Session = Depends(get_session),
):
    """Persisted scan history for the given kind (optionally scoped to a repo)."""
    stmt = select(ScanRun).where(ScanRun.kind == kind)
    if repo:
        stmt = stmt.where(ScanRun.repo == repo)
    stmt = stmt.order_by(ScanRun.created_at.desc()).limit(max(1, min(limit, 200)))
    return [_scan_out(row) for row in session.exec(stmt).all()]


@router.get("/adapters")
async def adapters(
    repo: str = "",
    path: str = "",
    ref: str | None = None,
    branch: str | None = None,
):
    if not repo or not path:
        raise HTTPException(status_code=400, detail={"error": {"code": "REPO_AND_PATH_REQUIRED"}})
    _, results = await _run_adapters(repo, path, ref or branch)
    return results
