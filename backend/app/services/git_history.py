"""Single-pass Git history churn mapper for Python functions."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from pydantic import BaseModel

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_REC_SEP = "\x1e"
_FIELD_SEP = "\x1f"


class FunctionHotspot(BaseModel):
    """Commit churn metrics for a function on a call path or across a repo."""

    id: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    commits: int
    lines_changed: int
    last_modified: str
    depth: int = 0


def get_git_hotspots(
    repo_root: str | Path | None,
    functions: list[dict[str, Any]],
    commit_limit: int = 50,
    top_n: int = 10,
) -> tuple[list[FunctionHotspot], int, bool]:
    """Maps the last N non-merge commits onto function line ranges in one git log call.

    Returns ``(hotspots, commits_analyzed, git_available)``.
    Hunks are matched against current function line spans (fast, single-pass).
    """
    if not repo_root or not functions:
        return [], 0, False

    root = Path(repo_root)
    if not root.is_dir():
        return [], 0, False

    limit = max(1, min(int(commit_limit), 500))
    by_file: dict[str, list[dict[str, Any]]] = {}
    for fn in functions:
        fp = str(fn.get("file_path") or "").replace("\\", "/").lstrip("./")
        if fp:
            by_file.setdefault(fp, []).append(fn)

    if not by_file:
        return [], 0, False

    cmd = [
        "git",
        "-c",
        "core.quotepath=false",
        "log",
        "--relative",
        "--no-merges",
        f"-n{limit}",
        "-U0",
        f"--format={_REC_SEP}%H{_FIELD_SEP}%aI",
        "--",
        *sorted(by_file.keys()),
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return [], 0, False

    if proc.returncode != 0:
        return [], 0, False

    stats: dict[str, dict[str, Any]] = {}
    commits_analyzed = 0

    for record in proc.stdout.split(_REC_SEP):
        if not record:
            continue
        lines = record.splitlines()
        if not lines or _FIELD_SEP not in lines[0]:
            continue
        _, commit_date = lines[0].split(_FIELD_SEP, 1)
        commits_analyzed += 1

        current_file: str | None = None
        seen_funcs: set[str] = set()

        for line in lines[1:]:
            if line.startswith("+++ "):
                raw_path = line[4:].strip()
                if raw_path == "/dev/null":
                    current_file = None
                else:
                    current_file = raw_path[2:] if raw_path.startswith("b/") else raw_path
                continue
            if current_file is None or not line.startswith("@@ "):
                continue

            match = _HUNK_RE.match(line)
            if not match:
                continue
            old_count = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_count = int(match.group(4)) if match.group(4) is not None else 1

            hunk_start = max(1, new_start)
            hunk_end = hunk_start if new_count == 0 else hunk_start + new_count - 1
            churn = old_count + new_count

            file_funcs = by_file.get(current_file)
            if not file_funcs:
                continue

            for fn in file_funcs:
                fn_start = int(fn.get("start_line") or 0)
                fn_end = int(fn.get("end_line") or 0)
                if fn_start <= hunk_end and hunk_start <= fn_end:
                    fid = fn["id"]
                    entry = stats.get(fid)
                    if entry is None:
                        entry = {
                            "fn": fn,
                            "commits": 0,
                            "lines_changed": 0,
                            "last_modified": commit_date.strip(),
                        }
                        stats[fid] = entry
                    if fid not in seen_funcs:
                        entry["commits"] += 1
                        seen_funcs.add(fid)
                    entry["lines_changed"] += churn

    ranked = sorted(
        stats.values(),
        key=lambda e: (
            -e["commits"],
            -e["lines_changed"],
            e["fn"]["file_path"],
            int(e["fn"].get("start_line") or 0),
        ),
    )[:top_n]

    hotspots = [
        FunctionHotspot(
            id=e["fn"]["id"],
            name=e["fn"]["name"],
            qualified_name=e["fn"]["qualified_name"],
            file_path=e["fn"]["file_path"],
            start_line=int(e["fn"].get("start_line") or 0),
            end_line=int(e["fn"].get("end_line") or 0),
            commits=e["commits"],
            lines_changed=e["lines_changed"],
            last_modified=e["last_modified"],
            depth=int(e["fn"].get("depth") or 0),
        )
        for e in ranked
    ]
    return hotspots, commits_analyzed, True

