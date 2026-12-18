"""Unit tests for FastAPI endpoints and offline persistence/fallback."""

import io
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.store import RepoStore
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_store(tmp_path: Path):
    """Uses an isolated temporary RepoStore for every API test."""
    store = RepoStore(data_dir=tmp_path / "repolens_data")
    with (
        patch("app.api.repositories.get_store", return_value=store),
        patch("app.retrieval.semantic_search.get_store", return_value=store),
        patch("app.retrieval.keyword_search.get_store", return_value=store),
        patch("app.retrieval.graph_search.get_store", return_value=store),
        patch("app.services.impact_service.get_store", return_value=store),
    ):
        yield store


def test_health_endpoints():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    res_neo4j = client.get("/health/neo4j")
    assert res_neo4j.status_code == 200
    assert "connected" in res_neo4j.json()

    res_llm = client.get("/health/llm")
    assert res_llm.status_code == 200
    assert "connected" in res_llm.json()


def test_repository_lifecycle_endpoints(tmp_path: Path):
    # Setup test mock repository
    repo_dir = tmp_path / "sample_repo"
    sub = repo_dir / "pkg"
    sub.mkdir(parents=True)
    (sub / "auth.py").write_text(
        "def verify_password(p):\n"
        "    return True\n\n"
        "def authenticate_user(u, p):\n"
        "    return verify_password(p)\n",
        encoding="utf-8",
    )

    with (
        patch(
            "app.embeddings.embedder.CodeEmbedder.embed_texts",
            side_effect=lambda texts, batch_size=None: [[0.9, 0.1, 0.0] for _ in texts],
        ),
        patch(
            "app.embeddings.embedder.CodeEmbedder.embed_query",
            return_value=[0.9, 0.1, 0.0],
        ),
    ):
        # 1. Register
        reg_resp = client.post(
            "/api/repositories",
            json={"path": str(repo_dir), "name": "test_api_repo"},
        )
        assert reg_resp.status_code == 201
        repo_data = reg_resp.json()
        repo_id = repo_data["id"]
        assert repo_data["name"] == "test_api_repo"

        # 2. List
        list_resp = client.get("/api/repositories")
        assert list_resp.status_code == 200
        assert any(r["id"] == repo_id for r in list_resp.json())

        # 3. Ingest
        ingest_resp = client.post(f"/api/repositories/{repo_id}/ingest")
        assert ingest_resp.status_code == 200
        ingest_data = ingest_resp.json()
        assert ingest_data["status"] == "success"
        assert ingest_data["repository"]["total_files"] == 1
        assert ingest_data["repository"]["total_functions"] == 2
        assert ingest_data["stats"]["calls"] >= 1

        # 4. Files
        files_resp = client.get(f"/api/repositories/{repo_id}/files")
        assert files_resp.status_code == 200
        assert "pkg/auth.py" in files_resp.json()

        # 5. File details
        file_detail = client.get(f"/api/repositories/{repo_id}/files/pkg/auth.py")
        assert file_detail.status_code == 200
        assert len(file_detail.json()["functions"]) == 2
        assert "def verify_password" in file_detail.json()["source"]

        # 6. Symbols
        symbols_resp = client.get(f"/api/repositories/{repo_id}/symbols?query=auth")
        assert symbols_resp.status_code == 200
        assert any(s["name"] == "authenticate_user" for s in symbols_resp.json())

        # 7. Graph data (must have valid endpoints for every edge)
        graph_resp = client.get(f"/api/repositories/{repo_id}/graph")
        assert graph_resp.status_code == 200
        g = graph_resp.json()
        node_ids = {n["id"] for n in g["nodes"]}
        assert len(node_ids) >= 3
        assert any(e["type"] == "CALLS" for e in g["edges"])
        for edge in g["edges"]:
            assert edge["source"] in node_ids
            assert edge["target"] in node_ids

        # 8. Search (offline fallback returns real hits)
        search_resp = client.post(
            f"/api/repositories/{repo_id}/search",
            json={"query": "verify_password", "limit": 2},
        )
        assert search_resp.status_code == 200
        search_hits = search_resp.json()
        assert len(search_hits) >= 1
        assert any(h["name"] == "verify_password" for h in search_hits)

        # 9. Chat
        chat_resp = client.post(
            f"/api/repositories/{repo_id}/chat",
            json={"query": "How does verify_password work?"},
        )
        assert chat_resp.status_code == 200
        assert "answer" in chat_resp.json()
        assert chat_resp.json()["retrieved_count"] >= 1

        # 10. Impact Analysis (offline fallback finds direct caller authenticate_user)
        impact_resp = client.post(
            f"/api/repositories/{repo_id}/impact",
            json={"function_name": "verify_password"},
        )
        assert impact_resp.status_code == 200
        impact_data = impact_resp.json()
        assert impact_data["target_function"] == "verify_password"
        assert any(c["name"] == "authenticate_user" for c in impact_data["direct_callers"])

        # 11. Delete
        del_resp = client.delete(f"/api/repositories/{repo_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"


def test_upload_zip_repository():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("myproj/app.py", "def greet():\n    return 'hi'\n")
    buf.seek(0)

    resp = client.post(
        "/api/repositories/upload",
        files={"file": ("myproj.zip", buf, "application/zip")},
        data={"name": "zip_repo"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "zip_repo"
    assert Path(data["root_path"]).is_dir()

    with patch(
        "app.embeddings.embedder.CodeEmbedder.embed_texts",
        side_effect=lambda texts, batch_size=None: [[0.5, 0.5, 0.0] for _ in texts],
    ):
        ingest_resp = client.post(f"/api/repositories/{data['id']}/ingest")
    assert ingest_resp.status_code == 200
    assert ingest_resp.json()["repository"]["total_files"] == 1


def test_register_invalid_directory():
    resp = client.post("/api/repositories", json={"path": "/nonexistent/path/12345"})
    assert resp.status_code == 400


def test_docs_and_configs_searchable_and_in_graph(tmp_path: Path):
    repo_dir = tmp_path / "mixed_repo"
    repo_dir.mkdir()
    (repo_dir / "main.py").write_text("def start_server():\n    return 8080\n", encoding="utf-8")
    (repo_dir / "README.md").write_text(
        "# Mixed Repo\nUses REDIS_URL for session caching.\n", encoding="utf-8"
    )
    (repo_dir / "config.yml").write_text("service:\n  port: 8080\n", encoding="utf-8")

    with (
        patch(
            "app.embeddings.embedder.CodeEmbedder.embed_texts",
            side_effect=lambda texts, batch_size=None: [[0.5, 0.5, 0.0] for _ in texts],
        ),
        patch(
            "app.embeddings.embedder.CodeEmbedder.embed_query",
            return_value=[0.5, 0.5, 0.0],
        ),
    ):
        reg = client.post("/api/repositories", json={"path": str(repo_dir), "name": "mixed_repo"})
        assert reg.status_code == 201
        repo_id = reg.json()["id"]

        ingest = client.post(f"/api/repositories/{repo_id}/ingest")
        assert ingest.status_code == 200
        assert ingest.json()["repository"]["total_files"] == 3
        assert ingest.json()["stats"]["file_chunks"] >= 2

        files = client.get(f"/api/repositories/{repo_id}/files").json()
        assert set(files) == {"README.md", "config.yml", "main.py"}

        readme_detail = client.get(f"/api/repositories/{repo_id}/files/README.md")
        assert readme_detail.status_code == 200
        assert readme_detail.json()["file_type"] == "doc"
        assert readme_detail.json()["language"] == "markdown"
        assert "REDIS_URL" in readme_detail.json()["source"]

        graph = client.get(f"/api/repositories/{repo_id}/graph").json()
        file_node_types = {
            n["file_path"]: n["type"]
            for n in graph["nodes"]
            if n["type"] in {"file", "doc", "config", "text"}
        }
        assert file_node_types["README.md"] == "doc"
        assert file_node_types["config.yml"] == "config"
        assert file_node_types["main.py"] == "file"

        search_hits = client.post(
            f"/api/repositories/{repo_id}/search",
            json={"query": "REDIS_URL", "limit": 5},
        ).json()
        assert any(h["file_path"] == "README.md" for h in search_hits)
