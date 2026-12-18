"""Code embedding generator using Hugging Face sentence-transformers."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any, ClassVar, Optional

from app.core.config import settings

if TYPE_CHECKING:
    from app.parser.models import ClassEntity, FunctionEntity

logger = logging.getLogger(__name__)


class CodeEmbedder:
    """Lazy-loading, process-cached code embedder producing normalized semantic vectors."""

    _MODEL_CACHE: ClassVar[dict[str, Any]] = {}
    _MODEL_LOCK: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        model_name: Optional[str] = None,
        device: Optional[str] = None,
    ) -> None:
        self.model_name = model_name or settings.embedding_model
        self.device = device or settings.embedding_device
        self._model: Any = None
        self._dimension = settings.embedding_dimension

    @property
    def model(self) -> Any:
        """Lazily instantiates and caches the SentenceTransformer model on first access."""
        if self._model is not None:
            return self._model

        cache_key = f"{self.model_name}@{self.device}"
        with self._MODEL_LOCK:
            if cache_key not in self._MODEL_CACHE:
                from sentence_transformers import SentenceTransformer

                logger.info("Loading embedding model %s on %s", self.model_name, self.device)
                loaded = SentenceTransformer(self.model_name, device=self.device)
                self._MODEL_CACHE[cache_key] = loaded
            self._model = self._MODEL_CACHE[cache_key]
            if hasattr(self._model, "get_embedding_dimension"):
                self._dimension = int(self._model.get_embedding_dimension())
            elif hasattr(self._model, "get_sentence_embedding_dimension"):
                self._dimension = int(self._model.get_sentence_embedding_dimension())
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_texts(self, texts: list[str], batch_size: Optional[int] = None) -> list[list[float]]:
        """Batch-embeds a list of text strings into normalized float vectors."""
        if not texts:
            return []
        effective_batch = batch_size or settings.embedding_batch_size
        embeddings = self.model.encode(
            texts,
            batch_size=effective_batch,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        """Embeds a single query string."""
        return self.embed_texts([query])[0]

    @staticmethod
    def format_function(fn: FunctionEntity) -> str:
        """Formats a function entity with structured metadata for semantic encoding."""
        doc = f"\nDocstring: {fn.docstring}" if fn.docstring else ""
        return (
            f"Function: {fn.name} in {fn.file_path}\n"
            f"Signature: {fn.signature}{doc}\n"
            f"Code:\n{fn.source}"
        )

    @staticmethod
    def format_class(cls: ClassEntity) -> str:
        """Formats a class entity with bases and docstring for semantic encoding."""
        bases = f" (inherits: {', '.join(cls.bases)})" if cls.bases else ""
        doc = f"\nDocstring: {cls.docstring}" if cls.docstring else ""
        methods = f"\nMethods: {', '.join(m.name for m in cls.methods)}" if cls.methods else ""
        return f"Class: {cls.name} in {cls.file_path}{bases}{doc}{methods}"

    @staticmethod
    def format_file_chunk(chunk: dict[str, Any]) -> str:
        """Formats a config, doc, or text file chunk for semantic encoding."""
        file_type = chunk.get("file_type", "text")
        language = chunk.get("language", "text")
        return (
            f"File ({file_type} / {language}): {chunk['file_path']} "
            f"(lines {chunk['start_line']}-{chunk['end_line']})\n"
            f"Content:\n{chunk['source']}"
        )
