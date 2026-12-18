"""Persistent local store and call-graph index for RepoLens.

Provides disk-backed repository metadata, parsed AST snapshots, function embeddings,
and resolved call-graph adjacency maps so RepoLens works reliably across restarts
and even when Neo4j is offline.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
from pathlib import Path
from typing import Any, Optional

from app.core.config import settings
from app.core.ids import make_chunk_id, make_func_id
from app.parser.models import FunctionEntity, ParsedFile, ParsedRepository


def _safe_dir_name(repo_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", repo_id)


def _module_from_file(file_path: str) -> str:
    clean = file_path.replace("\\", "/")
    if clean.endswith(".py"):
        clean = clean[:-3]
    parts = [p for p in clean.split("/") if p and p != "."]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def build_call_graph(
    repo_id: str,
    parsed_repo: ParsedRepository,
) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, list[str]]]:
    """Builds a resolved function catalog and forward/reverse call adjacency maps.

    Resolution priority for each call site:
    1. ``self.<method>`` / ``cls.<method>`` -> method on same class (or base class).
    2. Direct call ``name()`` -> function in same file, then imported symbol, then unique name.
    3. Qualified/aliased call ``obj.method()`` -> imported module symbol, then unique method name.
    """
    catalog: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[str]] = {}
    by_qual: dict[str, str] = {}
    by_file_global: dict[tuple[str, str], str] = {}
    by_class_method: dict[tuple[str, str, str], str] = {}
    by_class_name_only: dict[tuple[str, str], list[str]] = {}
    module_to_file: dict[str, str] = {}

    for pf in parsed_repo.files:
        mod_path = _module_from_file(pf.file_path)
        if mod_path:
            module_to_file[mod_path] = pf.file_path

        for cls in pf.classes:
            for method in cls.methods:
                fid = make_func_id(repo_id, pf.file_path, cls.name, method.name)
                catalog[fid] = _func_entry(fid, method, pf)
                by_name.setdefault(method.name, []).append(fid)
                by_qual[method.qualified_name] = fid
                by_class_method[(pf.file_path, cls.name, method.name)] = fid
                by_class_name_only.setdefault((cls.name, method.name), []).append(fid)

        for fn in pf.functions:
            fid = make_func_id(repo_id, pf.file_path, None, fn.name)
            catalog[fid] = _func_entry(fid, fn, pf)
            by_name.setdefault(fn.name, []).append(fid)
            by_qual[fn.qualified_name] = fid
            by_file_global[(pf.file_path, fn.name)] = fid

    forward: dict[str, list[str]] = {fid: [] for fid in catalog}
    reverse: dict[str, list[str]] = {fid: [] for fid in catalog}

    for pf in parsed_repo.files:
        import_aliases = _build_import_symbol_map(pf, module_to_file)
        class_bases = {cls.name: [b.split(".")[-1] for b in cls.bases] for cls in pf.classes}

        for fn in pf.get_all_functions():
            caller_id = make_func_id(repo_id, pf.file_path, fn.class_name, fn.name)
            seen_targets: set[str] = set()

            for site in fn.call_sites:
                targets = _resolve_site_targets(
                    callee_name=site.callee_name,
                    raw_expr=site.raw_expression,
                    caller_file=pf.file_path,
                    caller_class=fn.class_name,
                    class_bases=class_bases,
                    import_aliases=import_aliases,
                    by_file_global=by_file_global,
                    by_class_method=by_class_method,
                    by_class_name_only=by_class_name_only,
                    by_qual=by_qual,
                    by_name=by_name,
                )
                for tid in targets:
                    if tid != caller_id and tid not in seen_targets:
                        seen_targets.add(tid)
                        forward[caller_id].append(tid)
                        reverse[tid].append(caller_id)

            # Fallback if call_sites wasn't populated (e.g. manually constructed models)
            if not fn.call_sites and fn.calls:
                for callee in fn.calls:
                    for tid in by_name.get(callee, []):
                        if tid != caller_id and tid not in seen_targets:
                            seen_targets.add(tid)
                            forward[caller_id].append(tid)
                            reverse[tid].append(caller_id)

    return catalog, forward, reverse


def _func_entry(fid: str, fn: FunctionEntity, pf: ParsedFile) -> dict[str, Any]:
    return {
        "id": fid,
        "name": fn.name,
        "qualified_name": fn.qualified_name,
        "file_path": pf.file_path,
        "start_line": fn.start_line,
        "end_line": fn.end_line,
        "signature": fn.signature,
        "docstring": fn.docstring,
        "source": fn.source,
        "is_method": fn.is_method,
        "is_async": fn.is_async,
        "class_name": fn.class_name,
        "entity_type": "function",
        "language": "python",
    }


def build_file_chunks(
    repo_id: str,
    parsed_repo: ParsedRepository,
    chunk_lines: int = 60,
    overlap: int = 10,
) -> list[dict[str, Any]]:
    """Splits non-Python config, doc, and text files into line-range chunks for search."""
    chunks: list[dict[str, Any]] = []
    step = max(1, chunk_lines - overlap)

    for pf in parsed_repo.files:
        if pf.file_type == "python":
            continue
        text = pf.content
        if text is None:
            abs_path = Path(parsed_repo.root_path) / pf.file_path
            if abs_path.is_file():
                try:
                    text = abs_path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
        if not text or not text.strip():
            continue

        lines = text.splitlines()
        total = len(lines)
        start_idx = 0
        while start_idx < total:
            end_idx = min(total, start_idx + chunk_lines)
            chunk_text = "\n".join(lines[start_idx:end_idx])
            if chunk_text.strip():
                start_line = start_idx + 1
                end_line = end_idx
                file_name = Path(pf.file_path).name
                chunks.append(
                    {
                        "id": make_chunk_id(repo_id, pf.file_path, start_line, end_line),
                        "name": file_name,
                        "qualified_name": f"{pf.file_path}:{start_line}-{end_line}",
                        "file_path": pf.file_path,
                        "start_line": start_line,
                        "end_line": end_line,
                        "signature": f"{pf.file_type} ({pf.language})",
                        "docstring": None,
                        "source": chunk_text,
                        "entity_type": "file",
                        "file_type": pf.file_type,
                        "language": pf.language,
                    }
                )
            if end_idx >= total:
                break
            start_idx += step

    return chunks


def _build_import_symbol_map(
    pf: ParsedFile,
    module_to_file: dict[str, str],
) -> dict[str, str]:
    """Maps local imported symbol/module alias -> qualified module or symbol prefix."""
    mapping: dict[str, str] = {}
    cur_mod = _module_from_file(pf.file_path)
    cur_mod_parts = cur_mod.split(".") if cur_mod else []

    for imp in pf.imports:
        base_mod = imp.module or ""
        if imp.is_relative and imp.level > 0:
            trim = max(0, len(cur_mod_parts) - (imp.level - 1))
            prefix = ".".join(cur_mod_parts[:trim])
            base_mod = f"{prefix}.{base_mod}".strip(".") if base_mod else prefix

        reverse_alias = {orig: alias for alias, orig in imp.alias_map.items()}
        for name in imp.names:
            local_name = reverse_alias.get(name, name.split(".")[0])
            if imp.module is None:
                # import pkg.mod as m -> local_name -> full module path
                full_target = imp.alias_map.get(local_name, name)
                mapping[local_name] = full_target
            else:
                # from pkg.mod import fn as f -> local_name -> pkg.mod.fn
                mapping[local_name] = f"{base_mod}.{name}".strip(".")

    return mapping


def _resolve_site_targets(
    *,
    callee_name: str,
    raw_expr: str,
    caller_file: str,
    caller_class: Optional[str],
    class_bases: dict[str, list[str]],
    import_aliases: dict[str, str],
    by_file_global: dict[tuple[str, str], str],
    by_class_method: dict[tuple[str, str, str], str],
    by_class_name_only: dict[tuple[str, str], list[str]],
    by_qual: dict[str, str],
    by_name: dict[str, list[str]],
) -> list[str]:
    parts = raw_expr.split(".")

    # 1. self.method() / cls.method()
    if len(parts) >= 2 and parts[0] in {"self", "cls"} and caller_class:
        direct = by_class_method.get((caller_file, caller_class, callee_name))
        if direct:
            return [direct]
        for base in class_bases.get(caller_class, []):
            base_matches = by_class_name_only.get((base, callee_name), [])
            if base_matches:
                return base_matches

    # 2. Imported module/symbol call: mod_alias.fn() or imported_fn()
    root_ident = parts[0]
    if root_ident in import_aliases:
        resolved_prefix = import_aliases[root_ident]
        if len(parts) == 1:
            if resolved_prefix in by_qual:
                return [by_qual[resolved_prefix]]
        else:
            candidate_qual = f"{resolved_prefix}.{'.'.join(parts[1:])}"
            if candidate_qual in by_qual:
                return [by_qual[candidate_qual]]

    # 3. Direct call in same file
    if len(parts) == 1:
        same_file = by_file_global.get((caller_file, callee_name))
        if same_file:
            return [same_file]

    # 4. Repo-wide match by bare name
    candidates = by_name.get(callee_name, [])
    if len(candidates) == 1:
        return candidates
    if len(candidates) > 1:
        # Prefer non-method functions if this wasn't a method call, else return matching candidates
        if "." not in raw_expr:
            globals_only = [c for c in candidates if ":global:" in c]
            if globals_only:
                return globals_only
        return candidates
    return []


class RepoStore:
    """Thread-safe disk + in-memory store for repositories, ASTs, embeddings, and graphs."""

    def __init__(self, data_dir: Optional[str | Path] = None) -> None:
        self.data_dir = Path(data_dir or settings.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.repos_file = self.data_dir / "repositories.json"
        self._lock = threading.RLock()
        self._repos: dict[str, dict[str, Any]] = {}
        self._parsed: dict[str, ParsedRepository] = {}
        self._embeddings: dict[str, dict[str, list[float]]] = {}
        self._call_graphs: dict[
            str, tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, list[str]]]
        ] = {}
        self._load_index()

    def _load_index(self) -> None:
        if not self.repos_file.is_file():
            return
        try:
            data = json.loads(self.repos_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._repos = data
        except Exception:
            self._repos = {}

    def _save_index(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.repos_file.write_text(json.dumps(self._repos, indent=2), encoding="utf-8")

    def _repo_dir(self, repo_id: str) -> Path:
        return self.data_dir / _safe_dir_name(repo_id)

    def upsert_repo(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._repos[record["id"]] = dict(record)
            self._save_index()
            return dict(record)

    def get_repo(self, repo_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            rec = self._repos.get(repo_id)
            return dict(rec) if rec else None

    def list_repos(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._repos.values()]

    def delete_repo(self, repo_id: str) -> None:
        with self._lock:
            rec = self._repos.pop(repo_id, None)
            self._parsed.pop(repo_id, None)
            self._embeddings.pop(repo_id, None)
            self._call_graphs.pop(repo_id, None)
            self._save_index()

            repo_dir = self._repo_dir(repo_id)
            if repo_dir.is_dir():
                shutil.rmtree(repo_dir, ignore_errors=True)

            if rec and rec.get("managed_dir"):
                managed = Path(rec["managed_dir"])
                if managed.is_dir() and self.data_dir in managed.parents:
                    shutil.rmtree(managed, ignore_errors=True)

    def save_parsed(self, repo_id: str, parsed: ParsedRepository) -> None:
        with self._lock:
            self._parsed[repo_id] = parsed
            self._call_graphs[repo_id] = build_call_graph(repo_id, parsed)
            repo_dir = self._repo_dir(repo_id)
            repo_dir.mkdir(parents=True, exist_ok=True)
            (repo_dir / "parsed.json").write_text(parsed.model_dump_json(), encoding="utf-8")

    def get_parsed(self, repo_id: str) -> Optional[ParsedRepository]:
        with self._lock:
            if repo_id in self._parsed:
                return self._parsed[repo_id]
            parsed_file = self._repo_dir(repo_id) / "parsed.json"
            if parsed_file.is_file():
                try:
                    parsed = ParsedRepository.model_validate_json(
                        parsed_file.read_text(encoding="utf-8")
                    )
                    self._parsed[repo_id] = parsed
                    self._call_graphs[repo_id] = build_call_graph(repo_id, parsed)
                    return parsed
                except Exception:
                    return None
            return None

    def save_embeddings(self, repo_id: str, embeddings: dict[str, list[float]]) -> None:
        with self._lock:
            self._embeddings[repo_id] = dict(embeddings)
            repo_dir = self._repo_dir(repo_id)
            repo_dir.mkdir(parents=True, exist_ok=True)
            (repo_dir / "embeddings.json").write_text(
                json.dumps(embeddings), encoding="utf-8"
            )

    def get_embeddings(self, repo_id: str) -> dict[str, list[float]]:
        with self._lock:
            if repo_id in self._embeddings:
                return self._embeddings[repo_id]
            emb_file = self._repo_dir(repo_id) / "embeddings.json"
            if emb_file.is_file():
                try:
                    data = json.loads(emb_file.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        self._embeddings[repo_id] = data
                        return data
                except Exception:
                    return {}
            return {}

    def get_call_graph(
        self, repo_id: str
    ) -> Optional[tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, list[str]]]]:
        with self._lock:
            if repo_id in self._call_graphs:
                return self._call_graphs[repo_id]
            parsed = self.get_parsed(repo_id)
            if parsed is None:
                return None
            graph = build_call_graph(repo_id, parsed)
            self._call_graphs[repo_id] = graph
            return graph

    def get_search_candidates(self, repo_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Returns function and config/doc chunk dicts (with embeddings) for in-memory search."""
        repo_ids = [repo_id] if repo_id else list(self._repos.keys())
        candidates: list[dict[str, Any]] = []
        for rid in repo_ids:
            if not rid:
                continue
            embs = self.get_embeddings(rid)
            graph = self.get_call_graph(rid)
            if graph:
                catalog, _, _ = graph
                for fid, entry in catalog.items():
                    item = dict(entry)
                    item["repo_id"] = rid
                    if fid in embs:
                        item["embedding"] = embs[fid]
                    candidates.append(item)

            parsed = self.get_parsed(rid)
            if parsed:
                for chunk in build_file_chunks(rid, parsed):
                    item = dict(chunk)
                    item["repo_id"] = rid
                    if chunk["id"] in embs:
                        item["embedding"] = embs[chunk["id"]]
                    candidates.append(item)
        return candidates


_DEFAULT_STORE: Optional[RepoStore] = None


def get_store() -> RepoStore:
    """Returns the process-wide RepoStore singleton."""
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = RepoStore()
    return _DEFAULT_STORE
