# RepoLens — AI Codebase Intelligence Platform

RepoLens is an AI-powered codebase intelligence platform that transforms Python repositories into searchable knowledge graphs. It enables developers to explore code architecture, trace dependencies, evaluate change impact, and ask natural language questions grounded in verified code facts.

```
                    ┌─────────────────────────────────────────┐
                    │            RepoLens Frontend            │
                    │  React 18 + TS + Tailwind + React Flow  │
                    └────────────────────┬────────────────────┘
                                         │ REST API (/api, /health)
                                         ▼
┌──────────────────┐        ┌─────────────────────────┐        ┌──────────────────┐
│    MCP Client    │        │     FastAPI Backend     │◄───────┤ External vLLM /  │
│ (Claude / Cursor)├───────►│  Retrieval & Reasoning  │        │ OpenAI Compatible│
└──────────────────┘  stdio └────────────┬────────────┘        └──────────────────┘
                       /SSE              │ Cypher / Vector + Local Store
                                         ▼
                            ┌─────────────────────────┐
                            │      Neo4j Database     │
                            │   Knowledge Graph +     │
                            │    Vector Embeddings    │
                            └─────────────────────────┘
```

---

## Key Features

1. **Deterministic AST Parsing**: Structural analysis of Python source files extracting classes, functions, methods, docstrings, signatures, and call sites without executing code.
2. **Neo4j Knowledge Graph + Persistent Local Store**: Explicit graph representation (`CONTAINS`, `DEFINES`, `CALLS`, `INHERITS`, `HAS_METHOD`) backed by Neo4j and a persistent disk store so the platform continues working even when Neo4j is offline.
3. **Flexible Repository Registration**: Register codebases from a local directory path, a Git clone URL, or a `.zip` archive upload.
4. **Change Impact Analysis**: Blast-radius computation identifying directly and indirectly affected functions, affected files, and test suites across configurable traversal depths.
5. **Hybrid Retrieval**: Combines semantic vector similarity (`BAAI/bge-small-en-v1.5`), graph neighbor expansion, and keyword matching.
6. **vLLM / LLM Chat**: Codebase Q&A citing exact file paths and clickable line ranges, with graceful evidence fallback when inference is offline.
7. **Model Context Protocol (MCP)**: Native FastMCP server exposing `list_repositories`, `search_code`, `get_symbol`, `trace_dependencies`, `impact_analysis`, and `explain_architecture` over stdio or SSE.
8. **Interactive React Flow Graph Explorer**: Auto-laid-out dependency graph with pan/zoom, minimap, relationship filtering, focus search, and node inspector.

---

## Quick Start with Docker

```bash
cp .env.example .env
docker compose up --build
```

Services:
- **Frontend**: [http://localhost:3000](http://localhost:3000)
- **FastAPI Backend (Swagger Docs)**: [http://localhost:8080/docs](http://localhost:8080/docs)
- **Neo4j Browser**: [http://localhost:7474](http://localhost:7474) (User: `neo4j`, Password: `repolens_dev_password`)

To also expose the MCP server over SSE on port `8081`:

```bash
docker compose --profile mcp up --build
```

---

## Local Development Setup

### Backend Setup

```bash
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```
The Vite dev server starts at [http://localhost:5173](http://localhost:5173) and proxies `/api` and `/health` to `http://localhost:8080`.

---

## Model Context Protocol (MCP) Setup

```json
{
  "mcpServers": {
    "repolens": {
      "command": "python",
      "args": ["-m", "app.mcp.server"],
      "cwd": "/path/to/RepoLens/backend",
      "env": {
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USER": "neo4j",
        "NEO4J_PASSWORD": "repolens_dev_password"
      }
    }
  }
}
```

---

## Running Tests & Quality Checks

```bash
cd backend
pytest -v tests/unit
ruff check app tests
```

```bash
cd frontend
npm run build
```

---

## License

Apache-2.0 License.
