# RepoLens

RepoLens is an AI-powered codebase intelligence platform for Python repositories and their surrounding project files (configs, docs, manifests, and text assets). It parses Python code with Python's `ast` module, indexes configs and documentation into searchable chunks, builds a dependency and call graph in Neo4j (with a persistent local disk fallback), and serves an interactive UI, REST API, and MCP server for exploration, hybrid search, blast-radius impact analysis, and grounded Q&A.

```
                    ┌─────────────────────────────────────────┐
                    │            RepoLens Frontend            │
                    │  React 18 + TS + Tailwind + React Flow  │
                    └────────────────────┬────────────────────┘
                                         │ REST API (/api, /health)
                                         ▼
┌──────────────────┐        ┌─────────────────────────┐        ┌──────────────────┐
│    MCP Client    │        │     FastAPI Backend     │◄───────┤ External vLLM /  │
│ (Claude / Cursor)├───────►│  Parsing, Search & RAG  │        │ OpenAI-Compatible│
└──────────────────┘  stdio └────────────┬────────────┘        └──────────────────┘
                      / SSE              │
                           ┌─────────────┴─────────────┐
                           ▼                           ▼
              ┌─────────────────────────┐ ┌─────────────────────────┐
              │      Neo4j Database     │ │   Local RepoStore       │
              │  Knowledge Graph +      │ │  .repolens_data/        │
              │  Vector Indexes         │ │  (Offline Fallback)     │
              └─────────────────────────┘ └─────────────────────────┘
```

---

## Features

- **Python AST Parsing**: Extracts modules, docstrings, imports/aliases, classes, inheritance bases, functions, methods, signatures, and call sites without executing repository code.
- **Config & Docs Indexing**: Scans and indexes non-binary project files (`README.md`, `docker-compose.yml`, `pyproject.toml`, `.env.example`, `.github` workflows, SQL, shell scripts, etc.) into line-ranged `FileChunk` records for search and chat citations while skipping binaries, secret `.env` files, and `.gitignore` matches.
- **Neo4j Knowledge Graph + Local Persistence**: Models `Repository`, `File`, `FileChunk`, `Class`, and `Function` nodes with `CONTAINS`, `DEFINES`, `HAS_METHOD`, `HAS_CHUNK`, `INHERITS`, and `CALLS` edges. Automatically falls back to `.repolens_data/` on disk when Neo4j is offline.
- **Flexible Registration**: Register repositories from a local directory path, a Git clone URL, or a `.zip` archive upload.
- **Hybrid Retrieval**: Combines semantic cosine similarity (`BAAI/bge-small-en-v1.5`), graph neighborhood expansion, and keyword/identifier matching across both Python symbols and config/doc chunks.
- **Change Impact Analysis**: Computes upstream callers, affected files, test files, and severity (`LOW` / `MEDIUM` / `HIGH`) across multi-hop call paths before you edit a function.
- **Grounded Q&A Chat**: Connects to any OpenAI-compatible endpoint (such as vLLM) and returns inline `[file_path:start-end]` citations, falling back to retrieved evidence snippets when no LLM server is running.
- **Interactive Graph Explorer**: React Flow + Dagre visualization with pan/zoom, minimap, node type coloring (`file`, `class`, `function`, `config`, `doc`, `text`), relationship toggles, focus search, and side-drawer navigation.
- **MCP Server**: Built-in `FastMCP` server supporting `stdio`, `sse`, and `streamable-http` transports.

---

## Quick Start (Docker)

```bash
cp .env.example .env
docker compose up --build
```

Once running:
- **Frontend UI**: [http://localhost:3000](http://localhost:3000)
- **FastAPI Docs (Swagger)**: [http://localhost:8080/docs](http://localhost:8080/docs)
- **Neo4j Browser**: [http://localhost:7474](http://localhost:7474) (`neo4j` / `repolens_dev_password`)

To mount a host folder of repositories so Docker can register local paths under `/workspace/repos`, set `HOST_REPOS_DIR` in `.env` before starting:

```env
HOST_REPOS_DIR=/path/to/your/repos
```

To also run the MCP server over SSE on port `8081`:

```bash
docker compose --profile mcp up --build
```

---

## Local Development

### Prerequisites

- Python `>=3.11`
- Node.js `>=18`
- Optional: Neo4j `5.20+` and/or an OpenAI-compatible LLM server (both can be omitted; RepoLens runs in offline fallback mode using local disk storage)

### Backend

```bash
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server runs at [http://localhost:5173](http://localhost:5173) and proxies `/api` and `/health` requests to `http://localhost:8080`.

---

## Configuration

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Purpose |
|---|---|---|
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j Bolt URI |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | `repolens_dev_password` | Neo4j password |
| `LLM_BASE_URL` | `http://localhost:8000/v1` | OpenAI-compatible `/v1` base URL |
| `LLM_API_KEY` | `not-needed` | API key passed as Bearer token |
| `LLM_MODEL` | `meta-llama/Llama-3.1-8B-Instruct` | Model ID for chat and impact summaries |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Sentence-Transformers embedding model |
| `EMBEDDING_DEVICE` | `cpu` | Inference device (`cpu`, `cuda`, etc.) |
| `MAX_REPO_SIZE_MB` | `500` | Max `.zip` upload size |
| `MAX_FILE_SIZE_KB` | `512` | Max individual file size during scan |
| `MAX_FILES` | `10000` | Max files indexed per repository |
| `CORS_ORIGINS` | `["http://localhost:5173","http://localhost:3000"]` | Allowed CORS origins |

If no LLM server is running, ingestion, graph exploration, search, impact analysis, and MCP tools continue working normally, and Chat returns the ranked source snippets directly.

---

## Model Context Protocol (MCP)

Add RepoLens to Claude Desktop, Cursor, or another MCP client over `stdio`:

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

Or run standalone over SSE (`--transport sse`, port `8081` by default):

```bash
cd backend
python -m app.mcp.server --transport sse
```

Exposed MCP tools:
- `list_repositories` — list registered/indexed repositories
- `search_code` — hybrid semantic, keyword, and graph search across functions and doc/config chunks
- `get_symbol` — inspect signature, docstring, source, callers, and callees
- `trace_dependencies` — traverse callers, callees, and multi-hop call paths
- `impact_analysis` — compute blast radius, affected files, and test files for a function
- `explain_architecture` — summarize repository file, class, and function topology

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `GET` | `/health/neo4j` | Neo4j connectivity check |
| `GET` | `/health/llm` | LLM endpoint connectivity check |
| `POST` | `/api/repositories` | Register a local directory or clone a Git URL |
| `POST` | `/api/repositories/upload` | Upload and register a `.zip` repository archive |
| `GET` | `/api/repositories` | List registered repositories |
| `GET` | `/api/repositories/{id}` | Get repository metadata |
| `GET` | `/api/repositories/{id}/status` | Get indexing status and counts |
| `DELETE` | `/api/repositories/{id}` | Delete repository from store and Neo4j |
| `POST` | `/api/repositories/{id}/ingest` | Scan, parse, build graph, and compute embeddings |
| `GET` | `/api/repositories/{id}/files` | List indexed file paths |
| `GET` | `/api/repositories/{id}/files/{file_path}` | Get file contents, metadata, and AST entities |
| `GET` | `/api/repositories/{id}/symbols` | Search classes, functions, and methods |
| `GET` | `/api/repositories/{id}/graph` | Get subgraph nodes and edges for visualization |
| `POST` | `/api/repositories/{id}/search` | Run hybrid search |
| `POST` | `/api/repositories/{id}/chat` | Ask questions grounded in retrieved snippets |
| `POST` | `/api/repositories/{id}/impact` | Run change impact analysis for a function |

---

## Project Layout

```text
RepoLens/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI repository endpoints
│   │   ├── core/           # Config, deterministic IDs, local RepoStore & call graph
│   │   ├── embeddings/     # Sentence-Transformers embedder
│   │   ├── graph/          # Neo4j client, schema, batched ingester, Cypher queries
│   │   ├── ingestion/      # Directory scanner and ingestion pipeline
│   │   ├── llm/            # vLLM / OpenAI-compatible client and prompts
│   │   ├── mcp/            # FastMCP server (stdio / sse / streamable-http)
│   │   ├── parser/         # Python AST parser, call extractor, Pydantic models
│   │   ├── retrieval/      # Semantic, keyword, graph, and hybrid search engines
│   │   └── services/       # Chat (RAG) and change impact services
│   ├── tests/              # Unit and Neo4j integration tests
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── components/     # Navbar, repository registration modal
│   │   ├── pages/          # Dashboard, File Explorer, Graph Explorer, Impact, Chat
│   │   ├── services/       # Typed API client
│   │   └── types/          # TypeScript interfaces
│   ├── nginx.conf
│   ├── Dockerfile
│   └── package.json
├── docker-compose.yml
└── .env.example
```

---

## Tests & Checks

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

Apache-2.0
