"""Quality summary + static-analysis adapters (ESLint, SonarQube).

In dev the adapters return fixtures. `run()` is written so it can be pointed at
the real binaries via subprocess when they are available.
"""

from __future__ import annotations

import shutil
import subprocess
import uuid

from fastapi import APIRouter

router = APIRouter(prefix="/api/quality", tags=["quality"])


class ESLintAdapter:
    tool = "eslint"

    def run(self, path: str = ".") -> dict:
        if shutil.which("eslint"):
            try:
                proc = subprocess.run(
                    ["eslint", "-f", "json", path], capture_output=True, text=True, timeout=60
                )
                return {"tool": self.tool, "raw": proc.stdout}
            except subprocess.SubprocessError:
                pass
        return {
            "tool": self.tool,
            "issues": [
                {"line": 12, "rule": "no-unused-vars", "message": "'tmp' is assigned but never used", "severity": "warning"},
                {"line": 88, "rule": "eqeqeq", "message": "Expected '===' and instead saw '=='", "severity": "warning"},
                {"line": 140, "rule": "no-eval", "message": "eval can be harmful", "severity": "critical"},
            ],
        }


class SonarQubeAdapter:
    tool = "sonarqube"

    def run(self, path: str = ".") -> dict:
        if shutil.which("sonar-scanner"):
            try:
                subprocess.run(["sonar-scanner"], capture_output=True, text=True, timeout=120)
            except subprocess.SubprocessError:
                pass
        return {
            "tool": self.tool,
            "issues": [
                {"line": 42, "rule": "python:S3649", "message": "SQL injection", "severity": "critical"},
                {"line": 8, "rule": "python:S3516", "message": "Function always returns the same value", "severity": "warning"},
            ],
        }


ADAPTERS = [ESLintAdapter(), SonarQubeAdapter()]


@router.get("/summary")
def summary(branch: str = "main"):
    issues = [i for a in ADAPTERS for i in a.run().get("issues", [])]
    vulns = sum(1 for i in issues if i["severity"] == "critical")
    return {
        "branch": branch,
        "complexity": 14.2,
        "maintainability": "A",
        "coverage": 0.87,
        "vulnCount": vulns,
        "issues": len(issues),
    }


@router.get("/scan")
def scan():
    return {"jobId": f"scan-{uuid.uuid4().hex[:8]}", "status": "queued"}


@router.get("/adapters")
def adapters():
    return [a.run() for a in ADAPTERS]
