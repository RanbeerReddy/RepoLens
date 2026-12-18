"""Keyword and exact symbol search engine."""

from __future__ import annotations

import re
from typing import Any, Optional

from pydantic import BaseModel

from app.core.store import RepoStore, get_store
from app.graph.neo4j_client import Neo4jClient

KEYWORD_SEARCH_QUERY = """
MATCH (fn:Function)
WHERE ($repo_id IS NULL OR fn.repo_id = $repo_id)
  AND (
    fn.name = $term
    OR toLower(fn.name) = toLower($term)
    OR toLower(fn.qualified_name) CONTAINS toLower($term)
    OR toLower(coalesce(fn.docstring, '')) CONTAINS toLower($term)
    OR toLower(coalesce(fn.file_path, '')) CONTAINS toLower($term)
    OR toLower(coalesce(fn.source, '')) CONTAINS toLower($term)
  )
RETURN fn.id AS id,
       fn.name AS name,
       fn.qualified_name AS qualified_name,
       fn.file_path AS file_path,
       fn.start_line AS start_line,
       fn.end_line AS end_line,
       fn.signature AS signature,
       fn.docstring AS docstring,
       fn.source AS source,
       'python' AS language
LIMIT $limit
"""

CHUNK_KEYWORD_SEARCH_QUERY = """
MATCH (ch:FileChunk)
WHERE ($repo_id IS NULL OR ch.repo_id = $repo_id)
  AND (
    toLower(ch.name) CONTAINS toLower($term)
    OR toLower(ch.file_path) CONTAINS toLower($term)
    OR toLower(coalesce(ch.source, '')) CONTAINS toLower($term)
  )
RETURN ch.id AS id,
       ch.name AS name,
       ch.qualified_name AS qualified_name,
       ch.file_path AS file_path,
       ch.start_line AS start_line,
       ch.end_line AS end_line,
       ch.signature AS signature,
       null AS docstring,
       ch.source AS source,
       coalesce(ch.language, 'text') AS language
LIMIT $limit
"""


class KeywordResult(BaseModel):
    """Keyword search result with match score."""

    id: str
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    signature: str
    docstring: Optional[str] = None
    source: str
    language: str = "python"
    score: float


class KeywordSearchEngine:
    """Finds code entities via exact identifier, qualified name, and token matching."""

    def __init__(
        self,
        client: Optional[Neo4jClient] = None,
        store: Optional[RepoStore] = None,
    ) -> None:
        self.client = client
        self.store = store

    def search(
        self,
        query: str,
        limit: int = 10,
        repo_id: Optional[str] = None,
    ) -> list[KeywordResult]:
        """Searches Neo4j or local RepoStore for functions matching query terms."""
        terms = self._extract_identifiers(query)
        if not terms:
            return []

        if not self.client:
            store = self.store or get_store()
            candidates = store.get_search_candidates(repo_id=repo_id)
            return self.search_in_memory(query, candidates, limit=limit)

        results_map: dict[str, KeywordResult] = {}
        for term in terms:
            records = list(
                self.client.execute_read(
                    KEYWORD_SEARCH_QUERY,
                    {"term": term, "limit": limit, "repo_id": repo_id},
                )
            )
            try:
                records.extend(
                    self.client.execute_read(
                        CHUNK_KEYWORD_SEARCH_QUERY,
                        {"term": term, "limit": limit, "repo_id": repo_id},
                    )
                )
            except Exception:
                pass

            for r in records:
                score = self._compute_score(
                    term,
                    r["name"],
                    r["qualified_name"],
                    r.get("docstring") or "",
                    r.get("file_path") or "",
                    r.get("source") or "",
                )
                if r["id"] not in results_map or score > results_map[r["id"]].score:
                    results_map[r["id"]] = KeywordResult(
                        id=r["id"],
                        name=r["name"],
                        qualified_name=r["qualified_name"],
                        file_path=r["file_path"],
                        start_line=r["start_line"],
                        end_line=r["end_line"],
                        signature=r["signature"],
                        docstring=r.get("docstring"),
                        source=r["source"],
                        language=r.get("language") or "python",
                        score=score,
                    )

        sorted_results = sorted(results_map.values(), key=lambda x: x.score, reverse=True)
        return sorted_results[:limit]

    @staticmethod
    def search_in_memory(
        query: str,
        candidates: list[dict[str, Any]],
        limit: int = 10,
    ) -> list[KeywordResult]:
        """In-memory keyword search over candidates for testing and offline fallback."""
        terms = KeywordSearchEngine._extract_identifiers(query)
        if not terms or not candidates:
            return []

        results: list[KeywordResult] = []
        for cand in candidates:
            best_score = 0.0
            matched_terms = 0
            for term in terms:
                score = KeywordSearchEngine._compute_score(
                    term,
                    cand["name"],
                    cand.get("qualified_name", ""),
                    cand.get("docstring") or "",
                    cand.get("file_path") or "",
                    cand.get("source") or "",
                )
                if score > 0.0:
                    matched_terms += 1
                if score > best_score:
                    best_score = score

            if best_score > 0.0:
                # Slight multi-term boost capped at 1.0
                combined = min(1.0, best_score + 0.05 * max(0, matched_terms - 1))
                results.append(
                    KeywordResult(
                        id=cand["id"],
                        name=cand["name"],
                        qualified_name=cand.get("qualified_name", cand["name"]),
                        file_path=cand["file_path"],
                        start_line=cand["start_line"],
                        end_line=cand["end_line"],
                        signature=cand.get("signature", f"def {cand['name']}()"),
                        docstring=cand.get("docstring"),
                        source=cand.get("source", ""),
                        language=cand.get("language", "python"),
                        score=round(combined, 4),
                    )
                )

        results.sort(key=lambda x: x.score, reverse=True)
        return results[:limit]

    @staticmethod
    def _extract_identifiers(query: str) -> list[str]:
        """Extracts candidate identifiers and meaningful words from a natural query."""
        stop_words = {
            "the",
            "is",
            "in",
            "at",
            "of",
            "and",
            "or",
            "to",
            "a",
            "an",
            "how",
            "does",
            "where",
            "what",
            "which",
            "who",
            "why",
            "when",
            "are",
            "for",
            "with",
            "this",
            "that",
            "from",
            "defined",
            "function",
            "class",
            "method",
            "file",
            "code",
            "work",
            "works",
            "handled",
            "dependencies",
            "call",
            "calls",
        }
        tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", query)
        return [t for t in tokens if len(t) > 1 and t.lower() not in stop_words]

    @staticmethod
    def _compute_score(
        term: str,
        name: str,
        qualified_name: str,
        docstring: str = "",
        file_path: str = "",
        source: str = "",
    ) -> float:
        t_low = term.lower()
        n_low = name.lower()
        q_low = qualified_name.lower()

        if term == name:
            return 1.0
        if t_low == n_low:
            return 0.9
        if t_low in n_low:
            return 0.7
        if t_low in q_low:
            return 0.55
        if docstring and t_low in docstring.lower():
            return 0.45
        if file_path and t_low in file_path.lower():
            return 0.40
        if source and t_low in source.lower():
            return 0.30
        return 0.0
