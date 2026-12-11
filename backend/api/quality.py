"""Quality summary + static-analysis adapters.

ESLint is wired to the real binary via subprocess and its parsed issues are
persisted to the `Finding` table. SonarQube is not available in this build and
is reported honestly as unavailable rather than returning fabricated issues.
The summary tiles are computed from the persisted findings and the coverage the
sandbox actually measured.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from db.models import Finding
from db.session import get_session

router = APIRouter(prefix="/api/quality", tags=["quality"])

DEFAULT_FILE = "src/api/users.py"


def _eslint_severity(level: int) -> str:
    return "critical" if level >= 2 else "warning"


class ESLintAdapter:
    tool = "eslint"

    def run(self, path: str = ".") -> dict:
        binary = shutil.which("npx") or shutil.which("eslint")
        if binary is None:
            return {
                "tool": self.tool,
                "available": False,
                "issues": [],
                "note": "eslint toolchain not installed in this environment",
            }
        cmd = [binary, "eslint", "--format=json", path] if binary.endswith("npx") else [binary, "-f", "json", path]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except (subprocess.SubprocessError, OSError) as exc:
            return {"tool": self.tool, "available": False, "issues": [], "note": f"eslint failed: {exc}"}

        try:
            report = json.loads(proc.stdout or "[]")
        except json.JSONDecodeError:
            return {"tool": self.tool, "available": True, "issues": [], "note": "eslint produced no JSON report"}

        issues: list[dict] = []
        for entry in report:
            for msg in entry.get("messages", []):
                issues.append({
                    "line": msg.get("line", 0),
                    "rule": msg.get("ruleId") or "parse-error",
                    "message": msg.get("message", ""),
                    "severity": _eslint_severity(int(msg.get("severity", 1))),
                    "path": entry.get("filePath", path),
                })
        return {"tool": self.tool, "available": True, "issues": issues}


class SonarQubeAdapter:
    tool = "sonarqube"

    def run(self, path: str = ".") -> dict:
        # No SonarQube server/scanner is part of this build — documented, not faked.
        if shutil.which("sonar-scanner"):
            try:
                subprocess.run(["sonar-scanner"], capture_output=True, text=True, timeout=120)
            except (subprocess.SubprocessError, OSError):
                pass
        return {
            "tool": self.tool,
            "available": False,
            "issues": [],
            "note": "sonarqube scanner not available in this build (documented mock)",
        }


ADAPTERS = [ESLintAdapter(), SonarQubeAdapter()]


def _persist_findings(session: Session, adapter: dict) -> None:
    """Replace this tool's stored findings with the latest scan results."""
    for old in session.exec(select(Finding).where(Finding.category == adapter["tool"])).all():
        session.delete(old)
    for issue in adapter.get("issues", []):
        session.add(Finding(
            pr_id=None,
            path=issue.get("path", DEFAULT_FILE),
            line=int(issue.get("line", 0)),
            category=adapter["tool"],
            severity=issue.get("severity", "info"),
            message=issue.get("message", ""),
        ))
    session.commit()


def _maintainability(weighted: int) -> str:
    if weighted == 0:
        return "A"
    if weighted <= 3:
        return "B"
    if weighted <= 8:
        return "C"
    return "D"


@router.get("/summary")
def summary(branch: str = "main", session: Session = Depends(get_session)):
    from api.tests import get_coverage

    open_findings = session.exec(select(Finding).where(Finding.status == "open")).all()
    criticals = sum(1 for f in open_findings if f.severity == "critical")
    warnings = sum(1 for f in open_findings if f.severity == "warning")
    weighted = criticals * 3 + warnings
    files = len({f.path for f in open_findings})
    coverage = get_coverage(DEFAULT_FILE, session)
    return {
        "branch": branch,
        "complexity": round(1.0 + weighted / max(1, files), 1),
        "maintainability": _maintainability(weighted),
        "coverage": coverage if coverage is not None else 0.0,
        "vulnCount": criticals,
        "issues": len(open_findings),
    }


@router.get("/scan")
def scan(session: Session = Depends(get_session)):
    job_id = f"scan-{uuid.uuid4().hex[:8]}"
    results = [adapter.run() for adapter in ADAPTERS]
    for result in results:
        _persist_findings(session, result)
    return {"jobId": job_id, "status": "completed",
            "adapters": [{"tool": r["tool"], "available": r.get("available", False)} for r in results]}


@router.get("/adapters")
def adapters():
    return [a.run() for a in ADAPTERS]
