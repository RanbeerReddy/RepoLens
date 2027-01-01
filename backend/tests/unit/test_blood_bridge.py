"""Integration-lite unit tests for the optional Blood `repolens-brain` bridge."""

from pathlib import Path

from app.services import blood_bridge

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_blood_bridge_fallback_when_missing(monkeypatch):
    monkeypatch.setenv("BLOOD_BRAIN_BIN", str(REPO_ROOT / "brain" / "does-not-exist.exe"))
    assert blood_bridge.brain_binary() is None
    assert blood_bridge.fuzzy_rank("auth", ["authenticate_user"]) is None
    assert blood_bridge.reverse_blast_radius(2, [(0, 1)], 1, 3) is None
    assert blood_bridge.git_log(REPO_ROOT, 5) is None


def test_blood_bridge_native_subcommands():
    if blood_bridge.brain_binary() is None:
        return

    hits = blood_bridge.fuzzy_rank(
        "authuser",
        ["user_profile", "authenticate_user", "hash_password"],
        limit=5,
    )
    assert hits is not None and len(hits) >= 1
    assert hits[0][0] == 1

    # 0 -> 1 -> 2, reversed blast from 2 finds 1 at depth 1 and 0 at depth 2
    blast = blood_bridge.reverse_blast_radius(3, [(0, 1), (1, 2)], target_idx=2, max_depth=3)
    assert blast is not None
    assert dict(blast) == {1: 1, 0: 2}

    commits = blood_bridge.git_log(REPO_ROOT, limit=5)
    assert commits is not None and len(commits) >= 1
    assert len(str(commits[0]["oid"])) == 40
    assert int(commits[0]["timestamp"]) > 0
