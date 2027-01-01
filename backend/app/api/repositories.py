"""FastAPI repository endpoints for RepoLens."""

from __future__ import annotations

import io
import logging
import subprocess
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.ids import make_class_id, make_file_id, make_func_id, make_repo_id
from app.core.store import build_file_chunks, get_store
from app.embeddings.embedder import CodeEmbedder
from app.graph.ingester import GraphIngester
from app.graph.neo4j_client import Neo4jClient
from app.graph.schema import init_schema
from app.ingestion.pipeline import IngestionPipeline
from app.parser.models import ParsedRepository
from app.retrieval.hybrid_search import HybridSearchEngine, HybridSearchResult
from app.retrieval.semantic_search import SemanticSearchEngine
from app.services.blood_bridge import fuzzy_rank
from app.services.chat_service import ChatResponse, ChatService
from app.services.git_history import get_git_hotspots
from app.services.impact_service import ImpactReport, ImpactService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/repositories", tags=["Repositories"])


class RegisterRepoRequest(BaseModel):
    path: Optional[str] = Field(
        default=None, description="Local directory path to Python repository"
    )
    git_url: Optional[str] = Field(default=None, description="Git repository URL to clone")
    name: Optional[str] = Field(default=None, description="Human readable name")


class SearchRequest(BaseModel):
    query: str
    limit: int = 10


class ChatRequest(BaseModel):
    query: str
    top_k: int = 5


class ImpactRequest(BaseModel):
    function_name: str
    commit_limit: int = Field(default=50, ge=1, le=500)


def _resolve_local_path(raw_path: str) -> Optional[Path]:
    candidate = Path(raw_path).expanduser()
    if candidate.is_dir():
        return candidate.resolve()
    mount_root = Path(settings.repos_mount_dir)
    if mount_root.is_dir():
        rel = mount_root / raw_path.lstrip("/\\")
        if rel.is_dir():
            return rel.resolve()
    return None


def _ensure_parsed(repo_id: str) -> ParsedRepository:
    store = get_store()
    parsed = store.get_parsed(repo_id)
    if parsed is not None:
        return parsed

    repo_info = store.get_repo(repo_id)
    if not repo_info:
        raise HTTPException(status_code=404, detail="Repository not found")

    root_path = Path(repo_info["root_path"])
    if not root_path.is_dir():
        raise HTTPException(
            status_code=404,
            detail=f"Repository directory no longer exists: {repo_info['root_path']}",
        )

    pipeline = IngestionPipeline(
        max_file_size_bytes=settings.max_file_size_kb * 1024,
        max_files=settings.max_files,
    )
    parsed = pipeline.parse_repository(root_path, repo_name=repo_info["name"])
    store.save_parsed(repo_id, parsed)
    return parsed


@router.post("", status_code=201)
def register_repository(req: RegisterRepoRequest) -> dict[str, Any]:
    """Registers a local repository directory or clones a Git repository URL."""
    store = get_store()
    managed_dir: Optional[str] = None

    if req.git_url and req.git_url.strip():
        git_url = req.git_url.strip()
        inferred_name = git_url.rstrip("/").split("/")[-1]
        if inferred_name.endswith(".git"):
            inferred_name = inferred_name[:-4]
        repo_name = (req.name or inferred_name or "cloned-repo").strip()
        repo_id = make_repo_id(repo_name)
        clone_dest = store.data_dir / "_repos" / repo_id.replace(":", "_")
        clone_dest.parent.mkdir(parents=True, exist_ok=True)
        if clone_dest.exists():
            import shutil

            shutil.rmtree(clone_dest, ignore_errors=True)
        try:
            subprocess.run(
                ["git", "clone", "--depth", "100", git_url, str(clone_dest)],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.CalledProcessError as err:
            raise HTTPException(
                status_code=400,
                detail=f"Git clone failed: {err.stderr.strip() or err.stdout.strip()}",
            ) from err
        except Exception as err:
            raise HTTPException(status_code=400, detail=f"Git clone error: {err}") from err
        target_path = clone_dest.resolve()
        managed_dir = str(target_path)
    elif req.path and req.path.strip():
        resolved = _resolve_local_path(req.path.strip())
        if not resolved:
            raise HTTPException(status_code=400, detail=f"Invalid repository directory: {req.path}")
        target_path = resolved
        repo_name = (req.name or target_path.name).strip()
        repo_id = make_repo_id(repo_name)
    else:
        raise HTTPException(status_code=400, detail="Provide either 'path' or 'git_url'.")

    record = {
        "id": repo_id,
        "name": repo_name,
        "root_path": str(target_path),
        "status": "registered",
        "total_files": 0,
        "total_functions": 0,
        "total_classes": 0,
        "total_lines": 0,
        "managed_dir": managed_dir,
    }
    return store.upsert_repo(record)


@router.post("/upload", status_code=201)
async def upload_repository(
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
) -> dict[str, Any]:
    """Uploads a .zip archive containing a Python repository and registers it."""
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip archives are supported.")

    store = get_store()
    base_name = (name or Path(file.filename).stem or "uploaded-repo").strip()
    repo_id = make_repo_id(base_name)
    extract_root = (store.data_dir / "_repos" / repo_id.replace(":", "_")).resolve()

    if extract_root.exists():
        import shutil

        shutil.rmtree(extract_root, ignore_errors=True)
    extract_root.mkdir(parents=True, exist_ok=True)

    raw_bytes = await file.read()
    max_bytes = settings.max_repo_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Archive exceeds MAX_REPO_SIZE_MB ({settings.max_repo_size_mb} MB).",
        )

    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            for member in zf.infolist():
                member_path = (extract_root / member.filename).resolve()
                if extract_root not in member_path.parents and member_path != extract_root:
                    raise HTTPException(status_code=400, detail="Unsafe path inside zip archive.")
                if member.is_dir():
                    member_path.mkdir(parents=True, exist_ok=True)
                else:
                    member_path.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src, open(member_path, "wb") as dst:
                        dst.write(src.read())
    except zipfile.BadZipFile as err:
        raise HTTPException(status_code=400, detail="Invalid or corrupted zip file.") from err

    # Unwrap single top-level folder if zip wrapped everything inside one directory
    entries = [p for p in extract_root.iterdir() if p.name != "__MACOSX"]
    effective_root = entries[0] if len(entries) == 1 and entries[0].is_dir() else extract_root

    record = {
        "id": repo_id,
        "name": base_name,
        "root_path": str(effective_root.resolve()),
        "status": "registered",
        "total_files": 0,
        "total_functions": 0,
        "total_classes": 0,
        "total_lines": 0,
        "managed_dir": str(extract_root),
    }
    return store.upsert_repo(record)


@router.get("")
def list_repositories() -> list[dict[str, Any]]:
    """Lists all registered repositories from persistent store and Neo4j."""
    store = get_store()
    neo4j = Neo4jClient()
    try:
        if neo4j.ping():
            records = neo4j.execute_read(
                "MATCH (r:Repository) RETURN r.id AS id, r.name AS name, r.root_path AS root_path, "
                "r.total_files AS total_files, r.total_functions AS total_functions, "
                "r.total_classes AS total_classes, r.total_lines AS total_lines"
            )
            for r in records:
                existing = store.get_repo(r["id"])
                if not existing:
                    r["status"] = "indexed" if (r.get("total_files") or 0) > 0 else "registered"
                    store.upsert_repo(r)
    finally:
        neo4j.close()
    return store.list_repos()


@router.get("/{repo_id}")
def get_repository(repo_id: str) -> dict[str, Any]:
    """Gets details for a single repository."""
    store = get_store()
    repo = store.get_repo(repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo


@router.get("/{repo_id}/status")
def get_repository_status(repo_id: str) -> dict[str, Any]:
    """Gets indexing status and counts for a repository."""
    return get_repository(repo_id)


@router.delete("/{repo_id}")
def delete_repository(repo_id: str) -> dict[str, Any]:
    """Deletes repository from registry, local store, and Neo4j graph."""
    store = get_store()
    if not store.get_repo(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    neo4j = Neo4jClient()
    try:
        if neo4j.ping():
            neo4j.execute_write(
                "MATCH (r:Repository {id: $id}) "
                "OPTIONAL MATCH (r)-[:CONTAINS]->(f:File) "
                "OPTIONAL MATCH (f)-[:DEFINES]->(entity) "
                "OPTIONAL MATCH (f)-[:HAS_CHUNK]->(chunk:FileChunk) "
                "DETACH DELETE r, f, entity, chunk",
                {"id": repo_id},
            )
    finally:
        neo4j.close()

    store.delete_repo(repo_id)
    return {"status": "deleted", "id": repo_id}


@router.post("/{repo_id}/ingest")
def ingest_repository(repo_id: str) -> dict[str, Any]:
    """Parses Python AST, builds persisted index + Neo4j graph, and generates embeddings."""
    store = get_store()
    repo_info = store.get_repo(repo_id)
    if not repo_info:
        raise HTTPException(status_code=404, detail="Repository not found")

    repo_info["status"] = "indexing"
    store.upsert_repo(repo_info)

    pipeline = IngestionPipeline(
        max_file_size_bytes=settings.max_file_size_kb * 1024,
        max_files=settings.max_files,
    )
    try:
        parsed_repo = pipeline.parse_repository(repo_info["root_path"], repo_name=repo_info["name"])
    except Exception as err:
        repo_info["status"] = "failed"
        store.upsert_repo(repo_info)
        raise HTTPException(status_code=400, detail=f"Ingestion failed: {err}") from err

    store.save_parsed(repo_id, parsed_repo)

    _, forward_calls, _ = store.get_call_graph(repo_id) or ({}, {}, {})
    total_call_edges = sum(len(v) for v in forward_calls.values())

    repo_info.update(
        {
            "status": "indexed",
            "total_files": parsed_repo.total_files,
            "total_functions": parsed_repo.total_functions,
            "total_classes": parsed_repo.total_classes,
            "total_lines": parsed_repo.total_lines,
        }
    )
    store.upsert_repo(repo_info)

    stats: dict[str, Any] = {
        "neo4j_online": False,
        "files": parsed_repo.total_files,
        "classes": parsed_repo.total_classes,
        "functions": parsed_repo.total_functions,
        "calls": total_call_edges,
        "embedded_functions": 0,
        "embeddings_available": False,
    }

    # Generate embeddings (gracefully optional if model cannot be downloaded offline)
    embedder = CodeEmbedder()
    all_funcs = [fn for f in parsed_repo.files for fn in f.get_all_functions()]
    file_chunks = build_file_chunks(repo_id, parsed_repo)
    stats["file_chunks"] = len(file_chunks)
    func_embeddings: list[dict[str, Any]] = []
    chunk_embeddings: list[dict[str, Any]] = []
    emb_map: dict[str, list[float]] = {}

    if all_funcs or file_chunks:
        try:
            if all_funcs:
                texts = [embedder.format_function(fn) for fn in all_funcs]
                vectors = embedder.embed_texts(texts)
                for fn, vec in zip(all_funcs, vectors, strict=False):
                    fid = make_func_id(repo_id, fn.file_path, fn.class_name, fn.name)
                    emb_map[fid] = vec
                    func_embeddings.append({"id": fid, "embedding": vec})

            if file_chunks:
                chunk_texts = [embedder.format_file_chunk(ch) for ch in file_chunks]
                chunk_vectors = embedder.embed_texts(chunk_texts)
                for ch, vec in zip(file_chunks, chunk_vectors, strict=False):
                    emb_map[ch["id"]] = vec
                    chunk_embeddings.append({"id": ch["id"], "embedding": vec})

            store.save_embeddings(repo_id, emb_map)
            stats["embedded_functions"] = len(func_embeddings)
            stats["embedded_chunks"] = len(chunk_embeddings)
            stats["embeddings_available"] = True
        except Exception as err:
            logger.warning("Skipping embeddings generation during ingest: %s", err)
            stats["embedding_warning"] = str(err)

    neo4j = Neo4jClient()
    try:
        if neo4j.ping():
            init_schema(neo4j)
            ingester = GraphIngester(neo4j)
            graph_stats = ingester.ingest_repository(parsed_repo, repo_id=repo_id)
            stats.update({"neo4j_online": True, **graph_stats})

            search_engine = SemanticSearchEngine(client=neo4j, embedder=embedder, store=store)
            if func_embeddings:
                stored_count = search_engine.store_function_embeddings(func_embeddings)
                stats["embedded_functions"] = stored_count
            if chunk_embeddings:
                stored_chunks = search_engine.store_chunk_embeddings(chunk_embeddings)
                stats["embedded_chunks"] = stored_chunks
    finally:
        neo4j.close()

    return {"status": "success", "repository": repo_info, "stats": stats}


@router.get("/{repo_id}/files")
def list_files(repo_id: str) -> list[str]:
    """Lists relative file paths of all indexed Python files."""
    parsed = _ensure_parsed(repo_id)
    return [f.file_path for f in parsed.files]


@router.get("/{repo_id}/files/{file_path:path}")
def get_file_details(repo_id: str, file_path: str) -> dict[str, Any]:
    """Retrieves file source code and extracted AST entities."""
    parsed_repo = _ensure_parsed(repo_id)
    clean_path = file_path.replace("\\", "/")
    target_file = next((f for f in parsed_repo.files if f.file_path == clean_path), None)
    if not target_file:
        raise HTTPException(status_code=404, detail="File not found")

    abs_path = Path(parsed_repo.root_path) / clean_path
    source_text = (
        abs_path.read_text(encoding="utf-8", errors="replace")
        if abs_path.is_file()
        else (target_file.content or "")
    )

    return {
        "file_path": target_file.file_path,
        "file_type": target_file.file_type,
        "language": target_file.language,
        "total_lines": target_file.total_lines,
        "docstring": target_file.docstring,
        "source": source_text,
        "imports": [imp.model_dump() for imp in target_file.imports],
        "classes": [c.model_dump() for c in target_file.classes],
        "functions": [fn.model_dump() for fn in target_file.get_all_functions()],
    }


@router.get("/{repo_id}/symbols")
def list_symbols(repo_id: str, query: str = Query(default="")) -> list[dict[str, Any]]:
    """Lists functions and classes, using Blood Smith-Waterman fuzzy ranking when available."""
    parsed_repo = _ensure_parsed(repo_id)
    symbols: list[dict[str, Any]] = []

    for f in parsed_repo.files:
        for c in f.classes:
            symbols.append(
                {
                    "id": make_class_id(repo_id, f.file_path, c.name),
                    "name": c.name,
                    "qualified_name": c.qualified_name,
                    "kind": "class",
                    "file_path": f.file_path,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "docstring": c.docstring,
                }
            )
        for fn in f.get_all_functions():
            symbols.append(
                {
                    "id": make_func_id(repo_id, f.file_path, fn.class_name, fn.name),
                    "name": fn.name,
                    "qualified_name": fn.qualified_name,
                    "kind": "method" if fn.is_method else "function",
                    "file_path": f.file_path,
                    "start_line": fn.start_line,
                    "end_line": fn.end_line,
                    "signature": fn.signature,
                    "docstring": fn.docstring,
                    "class_name": fn.class_name,
                }
            )

    q = query.strip()
    if not q:
        return symbols

    fuzzy_hits = fuzzy_rank(q, [s["qualified_name"] for s in symbols], limit=len(symbols))
    if fuzzy_hits is not None:
        return [symbols[idx] for idx, _ in fuzzy_hits if 0 <= idx < len(symbols)]

    q_low = q.lower()
    return [
        s for s in symbols if q_low in s["name"].lower() or q_low in s["qualified_name"].lower()
    ]


@router.get("/{repo_id}/graph")
def get_graph_data(
    repo_id: str,
    focus: Optional[str] = Query(default=None),
    limit: int = Query(default=80, ge=10, le=300),
) -> dict[str, Any]:
    """
    Retrieves a connected, consistent subgraph of nodes and edges for the graph explorer.
    Ensures every returned edge has both endpoints present in `nodes`.
    """
    parsed_repo = _ensure_parsed(repo_id)
    store = get_store()
    call_graph = store.get_call_graph(repo_id)
    catalog, forward_calls, _ = call_graph if call_graph else ({}, {}, {})

    all_nodes: dict[str, dict[str, Any]] = {}
    all_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(
        nid: str,
        label: str,
        ntype: str,
        file_path: str = "",
        qualified_name: str = "",
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> None:
        if nid not in all_nodes:
            all_nodes[nid] = {
                "id": nid,
                "label": label,
                "type": ntype,
                "file_path": file_path,
                "qualified_name": qualified_name,
                "start_line": start_line,
                "end_line": end_line,
            }

    def add_edge(src: str, dst: str, etype: str) -> None:
        key = (src, dst, etype)
        if key not in seen_edges:
            seen_edges.add(key)
            all_edges.append({"source": src, "target": dst, "type": etype})

    class_lookup: dict[str, list[str]] = {}
    for f in parsed_repo.files:
        for c in f.classes:
            cid = make_class_id(repo_id, f.file_path, c.name)
            class_lookup.setdefault(c.name, []).append(cid)

    for f in parsed_repo.files:
        file_nid = make_file_id(repo_id, f.file_path)
        node_type = "file" if f.file_type == "python" else f.file_type
        add_node(
            file_nid,
            f.file_path.split("/")[-1],
            node_type,
            file_path=f.file_path,
            qualified_name=f.file_path,
        )

        for c in f.classes:
            c_nid = make_class_id(repo_id, f.file_path, c.name)
            add_node(
                c_nid,
                c.name,
                "class",
                file_path=f.file_path,
                qualified_name=c.qualified_name,
                start_line=c.start_line,
                end_line=c.end_line,
            )
            add_edge(file_nid, c_nid, "DEFINES")
            for base in c.bases:
                base_short = base.split(".")[-1]
                for base_nid in class_lookup.get(base_short, []):
                    add_edge(c_nid, base_nid, "INHERITS")

        for fn in f.get_all_functions():
            fn_nid = make_func_id(repo_id, f.file_path, fn.class_name, fn.name)
            add_node(
                fn_nid,
                f"{fn.name}()",
                "function",
                file_path=f.file_path,
                qualified_name=fn.qualified_name,
                start_line=fn.start_line,
                end_line=fn.end_line,
            )
            if fn.class_name:
                parent_cls_nid = make_class_id(repo_id, f.file_path, fn.class_name)
                add_edge(parent_cls_nid, fn_nid, "HAS_METHOD")
            else:
                add_edge(file_nid, fn_nid, "DEFINES")

            for callee_id in forward_calls.get(fn_nid, []):
                if callee_id in catalog:
                    add_edge(fn_nid, callee_id, "CALLS")

    # Select connected subgraph
    if focus and focus.strip():
        f_low = focus.strip().lower()
        seeds = [
            nid
            for nid, node in all_nodes.items()
            if f_low in node["label"].lower()
            or f_low in (node.get("qualified_name") or "").lower()
            or f_low in (node.get("file_path") or "").lower()
        ]
        selected_ids: set[str] = set()
        if seeds:
            adj: dict[str, list[str]] = {}
            for e in all_edges:
                adj.setdefault(e["source"], []).append(e["target"])
                adj.setdefault(e["target"], []).append(e["source"])
            q: deque[tuple[str, int]] = deque((s, 0) for s in seeds[:10])
            for s in seeds[:10]:
                selected_ids.add(s)
            while q and len(selected_ids) < limit:
                cur, depth = q.popleft()
                if depth >= 2:
                    continue
                for nbr in adj.get(cur, []):
                    if nbr not in selected_ids:
                        selected_ids.add(nbr)
                        q.append((nbr, depth + 1))
                        if len(selected_ids) >= limit:
                            break
        nodes_out = [all_nodes[nid] for nid in selected_ids]
    else:
        ordered_ids = list(all_nodes.keys())[:limit]
        selected_ids = set(ordered_ids)
        nodes_out = [all_nodes[nid] for nid in ordered_ids]

    edges_out = [
        e for e in all_edges if e["source"] in selected_ids and e["target"] in selected_ids
    ]
    return {"nodes": nodes_out, "edges": edges_out}


@router.post("/{repo_id}/search")
def search_repository(repo_id: str, req: SearchRequest) -> list[HybridSearchResult]:
    """Runs hybrid code search across the repository."""
    store = get_store()
    if not store.get_repo(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    _ensure_parsed(repo_id)

    neo4j = Neo4jClient()
    try:
        active_client = neo4j if neo4j.ping() else None
        hybrid = HybridSearchEngine(client=active_client)
        return hybrid.search(query=req.query, limit=req.limit, repo_id=repo_id)
    finally:
        neo4j.close()


@router.post("/{repo_id}/chat")
def chat_repository(repo_id: str, req: ChatRequest) -> ChatResponse:
    """Answers a question about the repository using grounded RAG."""
    store = get_store()
    if not store.get_repo(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    _ensure_parsed(repo_id)

    neo4j = Neo4jClient()
    try:
        active_client = neo4j if neo4j.ping() else None
        service = ChatService(neo4j_client=active_client)
        return service.ask(query=req.query, repo_id=repo_id, top_k=req.top_k)
    finally:
        neo4j.close()


@router.get("/{repo_id}/hotspots")
def get_repository_hotspots(
    repo_id: str,
    commits: int = Query(default=50, ge=1, le=500),
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    """Returns the most frequently changed Python functions over the last N commits."""
    store = get_store()
    repo_info = store.get_repo(repo_id)
    if not repo_info:
        raise HTTPException(status_code=404, detail="Repository not found")
    _ensure_parsed(repo_id)
    call_graph = store.get_call_graph(repo_id)
    funcs = list(call_graph[0].values()) if call_graph else []
    hotspots, commits_analyzed, git_available = get_git_hotspots(
        repo_info["root_path"],
        funcs,
        commit_limit=commits,
        top_n=limit,
    )
    return {
        "git_available": git_available,
        "commits_analyzed": commits_analyzed,
        "hotspots": [h.model_dump() for h in hotspots],
    }


@router.post("/{repo_id}/impact")
def impact_analysis_repository(repo_id: str, req: ImpactRequest) -> ImpactReport:
    """Runs change impact blast-radius analysis on a function."""
    store = get_store()
    if not store.get_repo(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found")
    _ensure_parsed(repo_id)

    neo4j = Neo4jClient()
    try:
        active_client = neo4j if neo4j.ping() else None
        service = ImpactService(neo4j_client=active_client, store=store)
        return service.analyze_impact(
            function_identifier=req.function_name,
            repo_id=repo_id,
            commit_limit=req.commit_limit,
        )
    finally:
        neo4j.close()
