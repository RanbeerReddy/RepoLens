"""Optional bridge to the native Blood `repolens-brain` CLI binary.

Provides Smith-Waterman fuzzy symbol ranking, CSR graph reverse-BFS blast radius,
and native read-only git log reading with seamless `None` fallback when the binary
is not built or unavailable.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

_DEFAULT_BIN = Path(__file__).resolve().parents[3] / "brain" / "repolens-brain.exe"


def brain_binary() -> Optional[Path]:
    """Returns the native Blood binary path if present on disk."""
    override = os.environ.get("BLOOD_BRAIN_BIN")
    if override:
        p = Path(override)
        return p if p.is_file() else None
    return _DEFAULT_BIN if _DEFAULT_BIN.is_file() else None


def _run(args: list[str], stdin_text: str = "", timeout: float = 10.0) -> Optional[str]:
    exe = brain_binary()
    if exe is None:
        return None
    try:
        proc = subprocess.run(
            [str(exe), *args],
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def fuzzy_rank(query: str, lines: list[str], limit: int = 50) -> Optional[list[tuple[int, int]]]:
    """Ranks `lines` with Blood's Smith-Waterman matcher; returns `[(index, score), ...]`."""
    if not query or not lines:
        return []
    out = _run(["fuzzy", query, str(max(1, limit))], stdin_text="\n".join(lines))
    if out is None:
        return None
    hits: list[tuple[int, int]] = []
    for line in out.splitlines():
        if "\t" not in line:
            continue
        idx_s, score_s = line.split("\t", 1)
        try:
            hits.append((int(idx_s), int(score_s)))
        except ValueError:
            continue
    return hits


def reverse_blast_radius(
    node_count: int,
    edges: list[tuple[int, int]],
    target_idx: int,
    max_depth: int = 3,
) -> Optional[list[tuple[int, int]]]:
    """Runs Blood's CSR `DiGraph` reverse BFS; returns `[(node_idx, depth), ...]`."""
    if node_count <= 0 or target_idx < 0 or target_idx >= node_count:
        return []
    payload = "\n".join(f"{src}\t{dst}" for src, dst in edges)
    out = _run(
        ["impact", str(node_count), str(target_idx), str(max(1, max_depth))],
        stdin_text=payload,
    )
    if out is None:
        return None
    hits: list[tuple[int, int]] = []
    for line in out.splitlines():
        if "\t" not in line:
            continue
        nid_s, depth_s = line.split("\t", 1)
        try:
            hits.append((int(nid_s), int(depth_s)))
        except ValueError:
            continue
    return hits


def git_log(repo_path: str | Path, limit: int = 50) -> Optional[list[dict[str, object]]]:
    """Reads recent commits natively via Blood's `pkg/git` (no git.exe subprocess)."""
    out = _run(["git-log", str(repo_path), str(max(1, min(int(limit), 500)))])
    if out is None:
        return None
    commits: list[dict[str, object]] = []
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        try:
            ts = int(parts[1])
        except ValueError:
            continue
        commits.append({"oid": parts[0], "timestamp": ts, "summary": parts[2]})
    return commits
