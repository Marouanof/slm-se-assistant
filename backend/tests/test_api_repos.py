"""Repository, tree, file and PR routes (live-GitHub contract)."""

from __future__ import annotations


def test_list_repos_returns_github_shape(client):
    repos = client.get("/api/repos").json()
    assert repos
    first = repos[0]
    for key in ("id", "name", "full_name", "owner", "default_branch", "private"):
        assert key in first
    assert isinstance(first["owner"], dict)
    assert "login" in first["owner"]
    # UI convenience aliases remain for the existing screens.
    assert first["fullName"] == first["full_name"]


def test_connect_repo_syncs_live(client):
    body = client.post("/api/repos/connect").json()
    assert body["connected"] is True
    assert body["repos"] == 1


def test_sync_prunes_repos_no_longer_on_github(client, repo):
    """Cached rows GitHub no longer returns must be pruned, not linger.

    Regression: the dashboard counts Repository rows while /api/repos returns
    only the live set, so stale rows (deleted/transferred repos, or a former
    token's repos) inflated the stat (8 shown for 3 real repositories).
    """
    from sqlmodel import Session, select

    from db.models import Finding, PullRequest, Repository
    from db.session import engine

    with Session(engine) as session:
        stale = Repository(owner="octo", name="deleted-demo", default_branch="main")
        session.add(stale)
        session.commit()
        session.refresh(stale)
        pr = PullRequest(repo_id=stale.id, number=1, title="old", author="alice")
        session.add(pr)
        session.commit()
        session.refresh(pr)
        session.add(
            Finding(pr_id=pr.id, repo="octo/deleted-demo", path="src/app.py", line=1,
                    category="bug", severity="warning", message="stale finding")
        )
        session.commit()
        stale_id = stale.id

    # The stubbed GitHub only returns octo/demo; listing repos runs the sync.
    repos = client.get("/api/repos").json()
    assert [r["fullName"] for r in repos] == ["octo/demo"]

    with Session(engine) as session:
        assert session.get(Repository, stale_id) is None
        assert (
            session.exec(select(PullRequest).where(PullRequest.repo_id == stale_id)).all() == []
        )

    stats = client.get("/api/metrics/dashboard").json()["stats"]
    assert stats["repositories"] == len(repos)


def test_list_branches_marks_default(client, repo):
    branches = client.get(f"/api/repos/{repo['id']}/branches").json()
    assert branches
    main = [b for b in branches if b["name"] == "main"]
    assert main and main[0]["default"] is True
    assert all("sha" in b and "protected" in b for b in branches)


def test_list_branches_missing_repo_404(client):
    assert client.get("/api/repos/999999/branches").status_code == 404


def test_tree_for_repo(client, repo):
    tree = client.get(f"/api/repos/{repo['id']}/tree").json()
    assert tree["name"]
    assert "children" in tree


def test_tree_missing_repo_404(client):
    assert client.get("/api/repos/999999/tree").status_code == 404


def test_file_content_and_404(client, repo):
    hit = client.get(f"/api/repos/{repo['id']}/files/src/app.py")
    assert hit.status_code == 200
    assert "content" in hit.json()
    assert client.get(f"/api/repos/{repo['id']}/files/does/not/exist.py").status_code == 404


def test_pulls_are_synced(client, repo):
    pulls = client.get(f"/api/repos/{repo['id']}/pulls").json()
    assert pulls and pulls[0]["number"] == 1
    assert pulls[0]["severity"] == "warning"  # from the `bug` label


def test_pull_diff(client, repo):
    data = client.get(f"/api/repos/{repo['id']}/pulls/1/diff").json()
    assert data["pr"] == 1
    assert "diff --git" in data["diff"]


def test_auto_debug_toggle(client, repo):
    off = client.put(f"/api/repos/{repo['id']}/settings/auto-debug", json={"enabled": False}).json()
    assert off["autoDebug"] is False
    on = client.put(f"/api/repos/{repo['id']}/settings/auto-debug", json={"enabled": True}).json()
    assert on["autoDebug"] is True


def test_auto_debug_missing_repo_404(client):
    assert client.put("/api/repos/999999/settings/auto-debug", json={"enabled": True}).status_code == 404


def test_repos_without_token_returns_503(client, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_token", "")
    assert client.get("/api/repos").status_code == 503


def test_list_repos_falls_back_to_cache_on_outage(client, repo, monkeypatch):
    """A transient DNS/connect failure must not blank the repo selector.

    Once a repository is cached, an unreachable GitHub serves the cached rows
    (tolerate_outage) instead of hanging or 500-ing every screen.
    """
    import httpx

    from integrations import github_app

    async def boom():
        raise httpx.ConnectError("temporary failure in name resolution")

    monkeypatch.setattr(github_app, "list_repos", boom)
    repos = client.get("/api/repos").json()
    assert repos and repos[0]["fullName"] == repo["fullName"]
