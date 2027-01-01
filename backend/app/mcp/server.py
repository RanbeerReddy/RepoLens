"""RepoLens Model Context Protocol (MCP) Server.

Exposes codebase intelligence, hybrid retrieval, symbol lookup, dependency tracing,
and change impact analysis to external AI assistants (Claude Desktop, Cursor, etc.).
Supports both Neo4j and local RepoStore fallback when Neo4j is offline.
"""

from __future__ import annotations

import argparse
from collections import deque
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from app.core.config import settings
from app.core.store import RepoStore, get_store
from app.graph.neo4j_client import Neo4jClient
from app.graph.queries import GraphQueries
from app.retrieval.hybrid_search import HybridSearchEngine
from app.services.git_history import get_git_hotspots
from app.services.impact_service import ImpactService

LIST_REPOS_QUERY = """
MATCH (r:Repository)
RETURN r.id AS id,
       r.name AS name,
       r.root_path AS root_path,
       r.total_files AS total_files,
       r.total_functions AS total_functions,
       r.total_classes AS total_classes,
       r.total_lines AS total_lines
ORDER BY r.name
"""

GET_SYMBOL_QUERY = """
MATCH (fn:Function)
WHERE (fn.name = $name OR fn.qualified_name = $name OR fn.id = $name)
  AND ($repo_id IS NULL OR fn.repo_id = $repo_id)
OPTIONAL MATCH (caller:Function)-[:CALLS]->(fn)
OPTIONAL MATCH (fn)-[:CALLS]->(callee:Function)
RETURN fn.id AS id,
       fn.name AS name,
       fn.qualified_name AS qualified_name,
       fn.file_path AS file_path,
       fn.start_line AS start_line,
       fn.end_line AS end_line,
       fn.signature AS signature,
       fn.docstring AS docstring,
       fn.source AS source,
       fn.is_method AS is_method,
       collect(DISTINCT caller.name) AS callers,
       collect(DISTINCT callee.name) AS callees
LIMIT 1
"""

EXPLAIN_ARCH_QUERY = """
MATCH (r:Repository)
WHERE ($repo_id IS NULL OR r.id = $repo_id)
OPTIONAL MATCH (r)-[:CONTAINS]->(f:File)
OPTIONAL MATCH (f)-[:DEFINES]->(fn:Function)
OPTIONAL MATCH (f)-[:DEFINES]->(c:Class)
RETURN r.id AS repo_id,
       r.name AS repo_name,
       r.root_path AS root_path,
       count(DISTINCT f) AS file_count,
       count(DISTINCT fn) AS function_count,
       count(DISTINCT c) AS class_count,
       collect(DISTINCT f.path)[0..10] AS sample_files
LIMIT 1
"""


def create_mcp_server(
    neo4j_client: Optional[Neo4jClient] = None,
    hybrid_engine: Optional[HybridSearchEngine] = None,
    impact_svc: Optional[ImpactService] = None,
    store: Optional[RepoStore] = None,
) -> FastMCP:
    """Factory creating configured FastMCP server instance."""
    server = FastMCP(
        "repolens",
        instructions="RepoLens AI Codebase Intelligence MCP Server",
        host=settings.mcp_server_host,
        port=settings.mcp_server_port,
    )

    client = neo4j_client or Neo4jClient()
    local_store = store or get_store()

    def _active_neo4j() -> Optional[Neo4jClient]:
        return client if client.ping() else None

    @server.tool()
    def list_repositories() -> list[dict[str, Any]]:
        """List all repositories currently registered and indexed in RepoLens."""
        if client.ping():
            return client.execute_read(LIST_REPOS_QUERY)
        repos = local_store.list_repos()
        return repos if repos else [{"status": "No repositories indexed (Neo4j offline)"}]

    @server.tool()
    def search_code(
        query: str,
        repo_id: Optional[str] = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Search codebase using hybrid retrieval (semantic, keyword, and graph).
        Returns matching symbols with verified file paths, line ranges, and source code.
        """
        engine = hybrid_engine or HybridSearchEngine(client=_active_neo4j())
        results = engine.search(query=query, limit=limit, repo_id=repo_id)
        return [
            {
                "name": r.name,
                "qualified_name": r.qualified_name,
                "file_path": r.file_path,
                "lines": f"{r.start_line}-{r.end_line}",
                "signature": r.signature,
                "docstring": r.docstring,
                "relevance_score": r.final_score,
                "retrieval_reasons": r.reasons,
                "source": r.source,
            }
            for r in results
        ]

    @server.tool()
    def get_symbol(
        symbol_name: str,
        repo_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Retrieve complete symbol details (signature, docstring, source, callers, callees).
        """
        if client.ping():
            records = client.execute_read(
                GET_SYMBOL_QUERY,
                {"name": symbol_name, "repo_id": repo_id},
            )
            if not records:
                return {"error": f"Symbol '{symbol_name}' not found."}
            return records[0]

        repo_ids = [repo_id] if repo_id else [r["id"] for r in local_store.list_repos()]
        for rid in repo_ids:
            graph = local_store.get_call_graph(rid)
            if not graph:
                continue
            catalog, forward, reverse = graph
            match = _find_symbol(catalog, symbol_name)
            if match:
                fid = match["id"]
                return {
                    **match,
                    "callers": [
                        catalog[c]["name"] for c in reverse.get(fid, []) if c in catalog
                    ],
                    "callees": [
                        catalog[c]["name"] for c in forward.get(fid, []) if c in catalog
                    ],
                }
        return {"error": f"Symbol '{symbol_name}' not found."}

    @server.tool()
    def trace_dependencies(
        symbol_name: str,
        depth: int = 2,
        repo_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Trace direct callers, callees, and multi-hop dependency execution paths for a function.
        """
        if client.ping():
            queries = GraphQueries(client)
            callers = queries.get_callers(symbol_name, repo_id=repo_id)
            callees = queries.get_callees(symbol_name, repo_id=repo_id)
            paths = queries.trace_dependencies(symbol_name, max_depth=depth, repo_id=repo_id)
            return {
                "symbol": symbol_name,
                "callers": callers,
                "callees": callees,
                "paths": paths,
            }

        repo_ids = [repo_id] if repo_id else [r["id"] for r in local_store.list_repos()]
        for rid in repo_ids:
            graph = local_store.get_call_graph(rid)
            if not graph:
                continue
            catalog, forward, reverse = graph
            match = _find_symbol(catalog, symbol_name)
            if not match:
                continue
            fid = match["id"]
            callers = [catalog[c] for c in reverse.get(fid, []) if c in catalog]
            callees = [catalog[c] for c in forward.get(fid, []) if c in catalog]
            max_d = max(1, min(depth, 5))
            paths: list[dict[str, Any]] = []
            q: deque[tuple[str, int, list[dict[str, Any]]]] = deque([(fid, 0, [match])])
            while q:
                cur, d, path_nodes = q.popleft()
                if d >= max_d:
                    continue
                for nxt in forward.get(cur, []):
                    if nxt not in catalog:
                        continue
                    nxt_node = catalog[nxt]
                    new_path = [*path_nodes, nxt_node]
                    paths.append({"path_nodes": new_path, "depth": d + 1})
                    if nxt not in {n["id"] for n in path_nodes}:
                        q.append((nxt, d + 1, new_path))
            return {
                "symbol": symbol_name,
                "callers": callers,
                "callees": callees,
                "paths": paths,
            }

        return {"symbol": symbol_name, "callers": [], "callees": [], "paths": []}

    @server.tool()
    def impact_analysis(
        function_name: str,
        repo_id: Optional[str] = None,
        commit_limit: int = 50,
    ) -> dict[str, Any]:
        """
        Run static change impact analysis + git churn hotspots on the call path.
        Returns impact level (LOW/MEDIUM/HIGH), dependents, affected files, tests, and hotspots.
        """
        svc = impact_svc or ImpactService(neo4j_client=_active_neo4j(), store=local_store)
        report = svc.analyze_impact(
            function_name, repo_id=repo_id, commit_limit=commit_limit
        )
        return report.model_dump()

    @server.tool()
    def git_hotspots(
        repo_id: Optional[str] = None,
        commits: int = 50,
        limit: int = 10,
    ) -> dict[str, Any]:
        """
        Return the most frequently changed Python functions over the last N commits.
        """
        repos = local_store.list_repos()
        target = local_store.get_repo(repo_id) if repo_id else (repos[0] if repos else None)
        if not target:
            return {"git_available": False, "commits_analyzed": 0, "hotspots": []}
        graph = local_store.get_call_graph(target["id"])
        funcs = list(graph[0].values()) if graph else []
        hotspots, analyzed, git_ok = get_git_hotspots(
            target["root_path"], funcs, commit_limit=commits, top_n=limit
        )
        return {
            "git_available": git_ok,
            "commits_analyzed": analyzed,
            "hotspots": [h.model_dump() for h in hotspots],
        }

    @server.tool()
    def explain_architecture(repo_id: Optional[str] = None) -> dict[str, Any]:
        """
        Summarize repository topology: total files, functions, classes, and top module samples.
        """
        if client.ping():
            records = client.execute_read(EXPLAIN_ARCH_QUERY, {"repo_id": repo_id})
            return records[0] if records else {"error": "No architecture data available"}

        repos = local_store.list_repos()
        target = (
            local_store.get_repo(repo_id)
            if repo_id
            else (repos[0] if repos else None)
        )
        if not target:
            return {"error": "No architecture data available"}
        parsed = local_store.get_parsed(target["id"])
        sample_files = [f.file_path for f in parsed.files[:10]] if parsed else []
        return {
            "repo_id": target["id"],
            "repo_name": target["name"],
            "root_path": target["root_path"],
            "file_count": target.get("total_files", 0),
            "function_count": target.get("total_functions", 0),
            "class_count": target.get("total_classes", 0),
            "sample_files": sample_files,
        }

    return server


def _find_symbol(catalog: dict[str, dict[str, Any]], name: str) -> Optional[dict[str, Any]]:
    if name in catalog:
        return catalog[name]
    for entry in catalog.values():
        if entry["qualified_name"] == name:
            return entry
    for entry in catalog.values():
        if entry["name"] == name:
            return entry
    return None


mcp = create_mcp_server()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run RepoLens MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
    )
    args = parser.parse_args()
    mcp.run(transport=args.transport)
