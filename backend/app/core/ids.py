"""Centralized deterministic identifier builders for RepoLens entities."""

from __future__ import annotations

import re
from typing import Optional


def make_repo_id(name: str) -> str:
    """Builds a stable, URL-safe repository ID."""
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip()).strip("-")
    return f"repo:{cleaned or 'repository'}"


def make_file_id(repo_id: str, file_path: str) -> str:
    """Builds a repository-scoped File node ID."""
    clean_path = file_path.replace("\\", "/").lstrip("./")
    return f"file:{repo_id}:{clean_path}"


def make_class_id(repo_id: str, file_path: str, class_name: str) -> str:
    """Builds a repository-scoped Class node ID."""
    clean_path = file_path.replace("\\", "/").lstrip("./")
    return f"class:{repo_id}:{clean_path}:{class_name}"


def make_func_id(
    repo_id: str,
    file_path: str,
    class_name: Optional[str],
    func_name: str,
) -> str:
    """Builds a repository-scoped Function/Method node ID."""
    clean_path = file_path.replace("\\", "/").lstrip("./")
    scope = class_name or "global"
    return f"func:{repo_id}:{clean_path}:{scope}:{func_name}"


def make_chunk_id(
    repo_id: str,
    file_path: str,
    start_line: int,
    end_line: int,
) -> str:
    """Builds a repository-scoped FileChunk node ID."""
    clean_path = file_path.replace("\\", "/").lstrip("./")
    return f"chunk:{repo_id}:{clean_path}:{start_line}-{end_line}"
