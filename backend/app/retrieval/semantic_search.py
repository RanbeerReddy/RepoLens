"""Semantic code search using Neo4j vector index with in-memory fallback."""

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np
from pydantic import BaseModel, Field

from app.core.store import RepoStore, get_store
from app.embeddings.embedder import CodeEmbedder
from app.graph.neo4j_client import Neo4jClient

logger = logging.getLogger(__name__)

UNWIND_STORE_EMBEDDINGS = """
UNWIND $batch AS row
MATCH (fn:Function {id: row.id})
SET fn.embedding = row.embedding
"""

UNWIND_STORE_CHUNK_EMBEDDINGS = """
UNWIND $batch AS row
MATCH (ch:FileChunk {id: row.id})
SET ch.embedding = row.embedding
"""

VECTOR_SEARCH_QUERY = """
CALL db.index.vector.queryNodes('function_embedding_idx', $limit, $query_embedding)
YIELD node, score
WHERE ($repo_id IS NULL OR node.repo_id = $repo_id)
RETURN node.id AS id,
       node.name AS name,
       node.qualified_name AS qualified_name,
       node.file_path AS file_path,
       node.start_line AS start_line,
       node.end_line AS end_line,
       node.signature AS signature,
       node.docstring AS docstring,
       node.source AS source,
       'python' AS language,
       score
ORDER BY score DESC
"""

CHUNK_VECTOR_SEARCH_QUERY = """
CALL db.index.vector.queryNodes('file_chunk_embedding_idx', $limit, $query_embedding)
YIELD node, score
WHERE ($repo_id IS NULL OR node.repo_id = $repo_id)
RETURN node.id AS id,
       node.name AS name,
       node.qualified_name AS qualified_name,
       node.file_path AS file_path,
       node.start_line AS start_line,
       node.end_line AS end_line,
       node.signature AS signature,
       null AS docstring,
       node.source AS source,
       coalesce(node.language, 'text') AS language,
       score
ORDER BY score DESC
"""


class SearchResult(BaseModel):
    """Semantic search candidate entity with similarity score."""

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
    score: float = Field(description="Cosine similarity score (0.0 to 1.0)")


class SemanticSearchEngine:
    """High-performance semantic code search engine."""

    def __init__(
        self,
        client: Optional[Neo4jClient] = None,
        embedder: Optional[CodeEmbedder] = None,
        store: Optional[RepoStore] = None,
    ) -> None:
        self.client = client
        self.embedder = embedder or CodeEmbedder()
        self.store = store

    def store_function_embeddings(self, functions_with_embeddings: list[dict[str, Any]]) -> int:
        """
        Stores precomputed embedding vectors on Function nodes in Neo4j.
        Input format: [{'id': func_id, 'embedding': [float, ...]}]
        """
        if not self.client or not functions_with_embeddings:
            return 0
        self.client.execute_write(
            UNWIND_STORE_EMBEDDINGS,
            {"batch": functions_with_embeddings},
        )
        return len(functions_with_embeddings)

    def store_chunk_embeddings(self, chunks_with_embeddings: list[dict[str, Any]]) -> int:
        """Stores precomputed embedding vectors on FileChunk nodes in Neo4j."""
        if not self.client or not chunks_with_embeddings:
            return 0
        self.client.execute_write(
            UNWIND_STORE_CHUNK_EMBEDDINGS,
            {"batch": chunks_with_embeddings},
        )
        return len(chunks_with_embeddings)

    def search(
        self,
        query: str,
        limit: int = 10,
        repo_id: Optional[str] = None,
    ) -> list[SearchResult]:
        """
        Executes semantic search against Neo4j vector index, or in-memory persisted vectors
        when Neo4j is offline.
        """
        if not self.client:
            store = self.store or get_store()
            candidates = store.get_search_candidates(repo_id=repo_id)
            if not any("embedding" in c for c in candidates):
                return []
            try:
                query_vector = self.embedder.embed_query(query)
            except Exception as err:
                logger.warning("Embedding unavailable for offline semantic search: %s", err)
                return []
            return self.search_in_memory(query_vector, candidates, limit=limit)

        try:
            query_vector = self.embedder.embed_query(query)
        except Exception as err:
            logger.warning("Embedding unavailable for semantic search: %s", err)
            return []

        records = list(
            self.client.execute_read(
                VECTOR_SEARCH_QUERY,
                {
                    "limit": limit,
                    "query_embedding": query_vector,
                    "repo_id": repo_id,
                },
            )
        )
        try:
            records.extend(
                self.client.execute_read(
                    CHUNK_VECTOR_SEARCH_QUERY,
                    {
                        "limit": limit,
                        "query_embedding": query_vector,
                        "repo_id": repo_id,
                    },
                )
            )
        except Exception as err:
            logger.debug("FileChunk vector query skipped: %s", err)

        by_id: dict[str, SearchResult] = {}
        for r in records:
            item = SearchResult(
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
                score=float(r["score"]),
            )
            if item.id not in by_id or item.score > by_id[item.id].score:
                by_id[item.id] = item

        results = sorted(by_id.values(), key=lambda r: r.score, reverse=True)
        return results[:limit]

    @staticmethod
    def search_in_memory(
        query_vector: list[float],
        candidates: list[dict[str, Any]],
        limit: int = 10,
    ) -> list[SearchResult]:
        """
        In-memory numpy cosine similarity fallback for offline mode or testing.
        Each candidate dict must have an 'embedding' key.
        """
        if not candidates or not query_vector:
            return []

        q_vec = np.array(query_vector, dtype=np.float32)
        q_norm = np.linalg.norm(q_vec)
        if q_norm == 0:
            return []
        q_vec = q_vec / q_norm

        scored: list[SearchResult] = []
        for cand in candidates:
            emb = cand.get("embedding")
            if not emb:
                continue
            c_vec = np.array(emb, dtype=np.float32)
            c_norm = np.linalg.norm(c_vec)
            if c_norm == 0:
                continue
            sim = float(np.dot(q_vec, c_vec / c_norm))
            scored.append(
                SearchResult(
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
                    score=sim,
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:limit]
