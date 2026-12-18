"""Core configuration module for RepoLens."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "repolens_dev_password"
    neo4j_database: str = "neo4j"

    # LLM / vLLM (OpenAI-compatible)
    llm_base_url: str = "http://localhost:8000/v1"
    llm_api_key: str = "not-needed"
    llm_model: str = "meta-llama/Llama-3.1-8B-Instruct"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048
    llm_timeout: float = 60.0

    # Embeddings
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = 384
    embedding_device: str = "cpu"
    embedding_batch_size: int = 32

    # Backend & CORS
    backend_host: str = "0.0.0.0"
    backend_port: int = 8080
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Ingestion & Persistence
    max_repo_size_mb: int = 500
    max_file_size_kb: int = 512
    max_files: int = 10000
    data_dir: str = str(Path(__file__).resolve().parent.parent.parent / ".repolens_data")
    repos_mount_dir: str = "/workspace/repos"

    # MCP Server
    mcp_server_host: str = "0.0.0.0"
    mcp_server_port: int = 8081

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        if isinstance(v, str):
            raw = v.strip()
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in raw.split(",") if part.strip()]
        return ["http://localhost:5173", "http://localhost:3000"]


settings = Settings()
