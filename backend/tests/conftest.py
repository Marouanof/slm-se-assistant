"""Shared pytest fixtures.

The suite runs against an isolated throwaway SQLite database and a deterministic
in-memory GitHub stub. The stub exists only in tests: production code always talks
to the live GitHub REST API. ``DATABASE_URL`` and integration settings are set
*before* any application module is imported.
"""

from __future__ import annotations

import os
import tempfile

_TMP_DIR = tempfile.mkdtemp(prefix="devslm-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db')}"
os.environ["GITHUB_TOKEN"] = "test-token"
os.environ["GITHUB_WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("LLM_BASE_URL", "http://localhost:8002")

TEST_LOCAL_SECRET = "test-local-password"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

# --- deterministic GitHub stub (tests only) ----------------------------------------------

FAKE_REPO = "octo/demo"

FAKE_FILES = {
    "src/app.py": "def add(a, b):\n    return a + b\n",
    "src/api/users.py": "def get_user(user_id):\n    return {'id': user_id}\n",
    "config/settings.py": (
        "AWS_ACCESS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n"
        "password = 'hunter2'\n"
    ),
    "requirements.txt": "pytest\n",
    "README.md": "# demo repository\n",
}

FAKE_DIFF = (
    "diff --git a/src/app.py b/src/app.py\n"
    "--- a/src/app.py\n"
    "+++ b/src/app.py\n"
    "@@ -1,2 +1,3 @@\n"
    " def add(a, b):\n"
    "+    # sum two numbers\n"
    "     return a + b\n"
)


# Branch-aware in-memory GitHub stub: each branch has its own file map seeded
# from FAKE_FILES ("main"), so write-mode commits on an edit branch do not leak
# onto other branches — mirroring real GitHub ref semantics.
BRANCH_FILES: dict[str, dict[str, str]] = {"main": dict(FAKE_FILES)}
FAKE_BRANCHES: list[str] = ["main"]


def _files_for(ref: str | None) -> dict[str, str]:
    return BRANCH_FILES.get(ref or "main", {})


def _tree(files: dict[str, str] | None = None) -> dict:
    files = FAKE_FILES if files is None else files
    root = {"name": "demo", "type": "dir", "children": []}
    dirs = {"": root}
    for path in files:
        parts = path.split("/")
        parent = root
        prefix = ""
        for part in parts[:-1]:
            prefix = f"{prefix}/{part}" if prefix else part
            if prefix not in dirs:
                child = {"name": part, "type": "dir", "children": []}
                parent["children"].append(child)
                dirs[prefix] = child
            parent = dirs[prefix]
        parent["children"].append({"name": parts[-1], "type": "file", "path": path})
    return root


async def _list_repos(force: bool = False):
    return [{
        "id": 1,
        "full_name": FAKE_REPO,
        "name": "demo",
        "owner": {"login": "octo", "id": 1},
        "default_branch": "main",
        "private": False,
    }]


async def _get_repo(repo: str):
    return {"full_name": repo, "default_branch": "main"}


async def _get_tree(repo: str, ref: str = "main", name: str = ""):
    return _tree(_files_for(ref))


async def _get_file(repo: str, path: str, ref: str | None = None):
    return _files_for(ref).get(path)


async def _list_branches(repo: str):
    return [
        {"name": name, "sha": f"sha-{i}", "protected": name == "main"}
        for i, name in enumerate(FAKE_BRANCHES)
    ]


async def _list_pulls(repo: str, limit: int = 10, state: str = "all"):
    return [{
        "number": 1,
        "title": "Add sum helper",
        "user": {"login": "alice"},
        "state": "open",
        "labels": [{"name": "bug"}],
        "changed_files": 1,
        "additions": 1,
        "deletions": 0,
        "created_at": "2026-01-01T00:00:00Z",
    }]


async def _get_pull_diff(repo: str, pr: int):
    return FAKE_DIFF


async def _compare_branches(repo: str, base: str, head: str, *, force: bool = False):
    return {
        "diff": FAKE_DIFF,
        "files": [{"filename": "src/app.py", "status": "modified", "additions": 1, "deletions": 0}],
        "aheadBy": 1,
        "behindBy": 0,
        "status": "ahead",
    }


async def _list_workflow_runs(repo: str, limit: int = 20):
    return [{
        "id": 1001,
        "name": "ci",
        "head_branch": "main",
        "head_sha": "abcdef1234567890",
        "status": "completed",
        "conclusion": "success",
        "html_url": "https://example.test/run/1001",
        "created_at": "2026-01-01T00:00:00Z",
    }]


async def _get_run_jobs(repo: str, run_id):
    return [{
        "id": 55,
        "name": "build",
        "status": "completed",
        "conclusion": "success",
        "steps": [
            {"name": "checkout", "status": "completed", "conclusion": "success"},
            {"name": "test", "status": "completed", "conclusion": "success"},
        ],
    }]


async def _get_job_logs(repo: str, job_id):
    return "checkout\nbuild ok\n"


async def _rerun_workflow_run(repo: str, run_id):
    _rerun_workflow_run.calls.append((repo, str(run_id)))


_rerun_workflow_run.calls = []


async def _create_pr_comment(repo: str, pr: int, body: str, path=None, line=None):
    return {"id": 9001, "html_url": "https://example.test/comment/9001"}


async def _commit_file(repo, path, content, branch, message, base_branch=None):
    if branch not in BRANCH_FILES:
        BRANCH_FILES[branch] = dict(_files_for(base_branch or "main"))
        FAKE_BRANCHES.append(branch)
    BRANCH_FILES[branch][path] = content
    _commit_file.last_base_branch = base_branch
    return {"sha": "abc123456789", "branch": branch, "path": path, "url": "https://example.test/commit"}


_commit_file.last_base_branch = None


async def _create_deployment(repo, ref, environment, description="DevSLM promotion"):
    return {"id": 42}


async def _create_deployment_status(repo, deployment_id, state, description="", environment_url=""):
    return {"id": 43}


@pytest.fixture(autouse=True)
def fake_github(monkeypatch):
    """Replace outbound GitHub calls with a deterministic in-memory repo."""
    from integrations import github_app

    for name, fn in {
        "list_repos": _list_repos,
        "get_repo": _get_repo,
        "list_branches": _list_branches,
        "get_tree": _get_tree,
        "get_file": _get_file,
        "list_pulls": _list_pulls,
        "get_pull_diff": _get_pull_diff,
        "compare_branches": _compare_branches,
        "list_workflow_runs": _list_workflow_runs,
        "get_run_jobs": _get_run_jobs,
        "get_job_logs": _get_job_logs,
        "rerun_workflow_run": _rerun_workflow_run,
        "create_pr_comment": _create_pr_comment,
        "commit_file": _commit_file,
        "create_deployment": _create_deployment,
        "create_deployment_status": _create_deployment_status,
    }.items():
        monkeypatch.setattr(github_app, name, fn)


@pytest.fixture(scope="session")
def client():
    from db.seed import seed_all
    from db.session import init_db
    from security.flags import seed_flags

    init_db()
    seed_all()
    seed_flags()

    from main import app

    with TestClient(app) as test_client:
        # Complete first-launch local security setup once for the shared test
        # client so individual API tests start authenticated.
        resp = test_client.post(
            "/api/auth/setup",
            json={
                "mode": "password",
                "secret": TEST_LOCAL_SECRET,
                "confirmSecret": TEST_LOCAL_SECRET,
            },
        )
        assert resp.status_code == 200
        test_client.headers["Authorization"] = f"Bearer {resp.json()['token']}"
        test_client.post("/api/auth/complete-onboarding")
        test_client.app_recovery_key = resp.json()["recoveryKey"]
        yield test_client


@pytest.fixture(autouse=True)
def _reset_safeguards(client):
    """Every test starts with the six safeguard flags at their configured defaults."""
    from config import settings
    from security.flags import FLAG_NAMES, set_flag

    for name in FLAG_NAMES:
        set_flag(name, bool(getattr(settings, name)))
    yield


@pytest.fixture
def repo(client):
    """The live (stubbed) repository, synced into the DB."""
    return client.get("/api/repos").json()[0]


@pytest.fixture
def auth_headers(client):
    resp = client.post(
        "/api/auth/unlock",
        json={"secret": TEST_LOCAL_SECRET},
    )
    return {"Authorization": f"Bearer {resp.json()['token']}"}
