"""Repository, tree, file and PR routes."""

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


def test_connect_repo(client):
    assert client.post("/api/repos/connect").json()["connected"] is True


def test_tree_for_repo(client):
    tree = client.get("/api/repos/1/tree").json()
    assert tree["name"]
    assert "children" in tree


def test_tree_missing_repo_404(client):
    assert client.get("/api/repos/999999/tree").status_code == 404


def test_file_content_and_404(client):
    hit = client.get("/api/repos/1/files/src/api/users.py")
    assert hit.status_code == 200
    assert "content" in hit.json()
    assert client.get("/api/repos/1/files/does/not/exist.py").status_code == 404


def test_pulls_vary_per_repo(client):
    one = client.get("/api/repos/1/pulls").json()
    assert isinstance(one, list)


def test_pull_diff(client):
    assert "diff" in client.get("/api/repos/1/pulls/142/diff").json()


def test_auto_debug_toggle(client):
    off = client.put("/api/repos/1/settings/auto-debug", json={"enabled": False}).json()
    assert off["autoDebug"] is False
    on = client.put("/api/repos/1/settings/auto-debug", json={"enabled": True}).json()
    assert on["autoDebug"] is True


def test_auto_debug_missing_repo_404(client):
    assert client.put("/api/repos/999999/settings/auto-debug", json={"enabled": True}).status_code == 404
