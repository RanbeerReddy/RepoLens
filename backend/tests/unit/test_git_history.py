"""Unit tests for single-pass Git history hotspot mapping."""

import subprocess
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.store import RepoStore
from app.main import app
from app.services.git_history import get_git_hotspots


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init")
    _git(repo_dir, "config", "user.email", "dev@example.com")
    _git(repo_dir, "config", "user.name", "Dev")


def test_git_hotspots_maps_and_deduplicates_commits(tmp_path: Path):
    repo = tmp_path / "repo"
    _init_repo(repo)
    f = repo / "service.py"

    f.write_text(
        "def stable():\n    return 1\n\ndef hot(x):\n    y = x + 1\n    return y\n",
        encoding="utf-8",
    )
    _git(repo, "add", "service.py")
    _git(repo, "commit", "-m", "initial")

    f.write_text(
        "def stable():\n    return 1\n\ndef hot(x):\n    y = x + 2\n    return y * 2\n",
        encoding="utf-8",
    )
    _git(repo, "add", "service.py")
    _git(repo, "commit", "-m", "update hot")

    f.write_text(
        "def stable():\n    return 1\n\ndef hot(x):\n    return (x + 2) * 2\n",
        encoding="utf-8",
    )
    _git(repo, "add", "service.py")
    _git(repo, "commit", "-m", "inline hot")

    funcs = [
        {
            "id": "fn:stable",
            "name": "stable",
            "qualified_name": "service.stable",
            "file_path": "service.py",
            "start_line": 1,
            "end_line": 2,
        },
        {
            "id": "fn:hot",
            "name": "hot",
            "qualified_name": "service.hot",
            "file_path": "service.py",
            "start_line": 4,
            "end_line": 5,
        },
    ]

    hotspots, analyzed, git_ok = get_git_hotspots(repo, funcs, commit_limit=50)
    assert git_ok is True
    assert analyzed == 3
    assert hotspots[0].name == "hot"
    assert hotspots[0].commits == 3
    assert hotspots[0].lines_changed > hotspots[1].lines_changed
    assert hotspots[1].name == "stable"
    assert hotspots[1].commits == 1


def test_git_hotspots_non_git_dir_returns_empty(tmp_path: Path):
    funcs = [
        {
            "id": "fn:a",
            "name": "a",
            "qualified_name": "m.a",
            "file_path": "m.py",
            "start_line": 1,
            "end_line": 2,
        }
    ]
    hotspots, analyzed, git_ok = get_git_hotspots(tmp_path, funcs)
    assert (hotspots, analyzed, git_ok) == ([], 0, False)


def test_api_hotspots_and_impact_include_git_churn(tmp_path: Path):
    repo = tmp_path / "git_proj"
    _init_repo(repo)
    f = repo / "app.py"
    f.write_text(
        "def helper():\n    return 1\n\ndef entry():\n    return helper()\n",
        encoding="utf-8",
    )
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "init")
    f.write_text(
        "def helper():\n    return 2\n\ndef entry():\n    return helper()\n",
        encoding="utf-8",
    )
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "bump helper")

    store = RepoStore(data_dir=tmp_path / "data")
    client = TestClient(app)
    with (
        patch("app.api.repositories.get_store", return_value=store),
        patch("app.services.impact_service.get_store", return_value=store),
        patch(
            "app.embeddings.embedder.CodeEmbedder.embed_texts",
            side_effect=lambda texts, batch_size=None: [[0.5, 0.5] for _ in texts],
        ),
    ):
        reg = client.post("/api/repositories", json={"path": str(repo), "name": "git_proj"})
        assert reg.status_code == 201
        repo_id = reg.json()["id"]
        assert client.post(f"/api/repositories/{repo_id}/ingest").status_code == 200

        hs = client.get(f"/api/repositories/{repo_id}/hotspots?commits=50&limit=5")
        assert hs.status_code == 200
        body = hs.json()
        assert body["git_available"] is True
        assert body["commits_analyzed"] == 2
        assert body["hotspots"][0]["name"] == "helper"
        assert body["hotspots"][0]["commits"] == 2

        imp = client.post(
            f"/api/repositories/{repo_id}/impact",
            json={"function_name": "helper", "commit_limit": 50},
        )
        assert imp.status_code == 200
        imp_body = imp.json()
        assert imp_body["git_available"] is True
        assert imp_body["hotspots"][0]["name"] == "helper"
        assert imp_body["hotspots"][0]["commits"] == 2
