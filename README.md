<div align="center">

# RepoLens

**Local-first AI codebase intelligence for Python repositories, configs, docs, and Git history.**

Parse code with zero execution, visualize call graphs in React Flow, trace blast-radius impact + Git churn hotspots, search with hybrid vectors + optional Blood native fuzzy ranking, and connect Claude/Cursor over MCP — online with Neo4j & vLLM or completely offline.

<p>
  <a href="https://github.com/RanbeerReddy/RepoLens/stargazers">
    <img src="https://img.shields.io/github/stars/RanbeerReddy/RepoLens?style=for-the-badge&logo=github&color=6366f1" alt="GitHub Stars" />
  </a>
  <a href="https://github.com/RanbeerReddy/RepoLens/network/members">
    <img src="https://img.shields.io/github/forks/RanbeerReddy/RepoLens?style=for-the-badge&logo=github&color=0ea5e9" alt="GitHub Forks" />
  </a>
  <a href="https://github.com/RanbeerReddy/RepoLens/issues">
    <img src="https://img.shields.io/github/issues/RanbeerReddy/RepoLens?style=for-the-badge&color=f59e0b" alt="GitHub Issues" />
  </a>
  <a href="https://github.com/RanbeerReddy/RepoLens/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/RanbeerReddy/RepoLens/ci.yml?branch=main&style=for-the-badge&label=CI" alt="CI Status" />
  </a>
  <a href="https://github.com/RanbeerReddy/RepoLens/blob/main/LICENSE">
    <img src="https://img.shields.io/github/license/RanbeerReddy/RepoLens?style=for-the-badge&color=10b981" alt="License: Apache 2.0" />
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 18" />
  <img src="https://img.shields.io/badge/TypeScript-5.6-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Neo4j-5.20+-4581C3?style=flat-square&logo=neo4j&logoColor=white" alt="Neo4j" />
  <img src="https://img.shields.io/badge/MCP-FastMCP-111827?style=flat-square" alt="MCP" />
  <img src="https://img.shields.io/badge/Blood-0.0.28_Sidecar-dc2626?style=flat-square" alt="Blood Sidecar" />
</p>

<p>
  <a href="#quick-start">Quick Start</a> •
  <a href="#features">Features</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#mcp-server">MCP Server</a> •
  <a href="#api-reference">API Reference</a> •
  <a href="#blood-native-sidecar-optional">Blood Sidecar</a> •
  <a href="#roadmap">Roadmap</a>
</p>

</div>

---

## Why RepoLens?

Most AI coding tools either dump raw files into a context window or require cloud indexing. RepoLens builds a **local, deterministic structural map** of your repository:

- **Know what breaks before editing** — reverse call-graph traversal + affected test detection + Git churn hotspots on the exact call path.
- **Read more than just `.py` files** — Python gets full AST & call-graph analysis; configs, docs, workflows, SQL, and shell scripts are chunked and indexed for search and chat citations.
- **Works even without Docker, Neo4j, or an LLM** — persists parsed graphs and embeddings to `.repolens_data/` on disk and degrades gracefully when external services are offline.
- **Agent-ready** — ships a built-in `FastMCP` server (`stdio`, `sse`, `streamable-http`) so Claude Desktop, Cursor, and other MCP clients can query your codebase directly.

---

## Features

| Capability | What it does |
|---|---|
| **Python AST Parser** | Extracts modules, docstrings, imports/aliases, classes, inheritance bases, functions, methods, signatures, and call sites without executing code. |
| **Configs, Docs & Text Indexing** | Indexes `README.md`, `docker-compose.yml`, `pyproject.toml`, `.env.example`, `.github` workflows, SQL, shell scripts, and other readable text files as line-ranged `FileChunk` records while skipping binaries, secret `.env` files, and `.gitignore` matches. |
| **Knowledge Graph + Offline Store** | Models `Repository`, `File`, `FileChunk`, `Class`, and `Function` nodes (`CONTAINS`, `DEFINES`, `HAS_METHOD`, `HAS_CHUNK`, `INHERITS`, `CALLS`) in Neo4j with automatic fallback to `.repolens_data/`. |
| **Git Time-Machine & Hotspots** | Single-pass `git log --relative --no-merges -U0` hunk mapper ranks the most-changed functions across the repo (`GET /hotspots`) and on any function's call path (`POST /impact`). |
| **Optional Blood Native Sidecar** | Compiled `brain/repolens-brain.exe` (`fuzzy`, `graph`, `git`) accelerates Smith-Waterman fuzzy symbol search in `GET /symbols` and includes bridged CSR reverse-BFS and native `git-log` subcommands. |
| **Hybrid Retrieval** | Combines semantic cosine similarity (`BAAI/bge-small-en-v1.5`), graph neighborhood expansion, and keyword matching across functions and config/doc chunks. |
| **Grounded Q&A Chat** | Connects to any OpenAI-compatible API (e.g., vLLM) and returns inline `[file_path:start-end]` citations, or ranked evidence snippets when no LLM server is running. |
| **Interactive Graph Explorer** | React Flow + Dagre UI with pan/zoom, minimap, node coloring (`file`, `class`, `function`, `config`, `doc`, `text`), focus search, edge filters, and source jump links. |
| **Flexible Registration** | Register a local folder, clone a Git URL (`--depth 100` to preserve commit history), or upload a `.zip` archive. |

---

## Architecture

```mermaid
flowchart LR
    UI["Frontend\nReact 18 + TS + Tailwind + React Flow"] -->|REST /api, /health| API["Backend\nFastAPI + Hybrid Search + RAG"]
    MCP["MCP Clients\nClaude Desktop / Cursor"] -->|stdio / SSE| MCP_SRV["FastMCP Server\n7 Tools"]
    MCP_SRV --> API_CORE["Shared Core\nStore, Graph, Impact, Git History"]
    API --> API_CORE
    API -->|OpenAI-compatible /v1| LLM["vLLM / External LLM\n(Optional)"]
    API_CORE --> NEO4J["Neo4j 5.20+\nGraph + Vector Indexes\n(Optional)"]
    API_CORE --> STORE["Local RepoStore\n.repolens_data/\n(Offline Fallback)"]
    API_CORE -.->|Optional fuzzy/graph/git| BRAIN["repolens-brain\nBlood Native Sidecar"]
```

---

## Quick Start

### Option 1: Docker Compose (full stack)

```bash
git clone https://github.com/RanbeerReddy/RepoLens.git
cd RepoLens
cp .env.example .env
docker compose up --build
```

| Service | URL |
|---|---|
| **Frontend UI** | http://localhost:3000 |
| **Backend API / Swagger Docs** | http://localhost:8080/docs |
| **Neo4j Browser** | http://localhost:7474 (`neo4j` / `repolens_dev_password`) |

To expose the MCP server over SSE on port `8081`:

```bash
docker compose --profile mcp up --build
```

To mount local repositories into Docker at `/workspace/repos`, set `HOST_REPOS_DIR` in `.env`:

```env
HOST_REPOS_DIR=/path/to/your/repos
```

### Option 2: Local Development (zero Docker required)

**Prerequisites:** Python `>=3.11`, Node.js `>=18` (Neo4j and an LLM server are optional).

```bash
# Backend
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

```bash
# Frontend (in a second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — Vite proxies `/api` and `/health` to `http://localhost:8080`.

---

## Blood Native Sidecar (Optional)

`brain/` contains an optional standalone CLI written in [Blood](https://github.com/anomalyco/blood) (`0.0.28`) using `fuzzy`, `graph`, and `git`:

| Subcommand | Status in RepoLens | Description |
|---|---|---|
| `fuzzy <query> <limit>` | **Live** in `GET /api/repositories/{id}/symbols?query=...` | Pure Smith-Waterman fuzzy ranking (`impct` → `ImpactService`). |
| `impact <nodes> <target> <depth>` | Built & bridged (`blood_bridge.reverse_blast_radius`) | CSR `DiGraph` reverse BFS blast radius. |
| `git-log <repo_path> <limit>` | Built & bridged (`blood_bridge.git_log`) | Native `.git/` commit log reader (no `git.exe` subprocess). |

If `brain/repolens-brain.exe` is missing (for example on Linux/Docker/CI), RepoLens falls back cleanly to Python. Set `BLOOD_BRAIN_BIN` to point at a custom binary path.

```bash
# From brain/ (with Blood 0.0.28, Clang/LLVM 16+, and on Windows the VS x64 environment)
cd brain
blood lint
blood test
blood build -o repolens-brain.exe
```

---

## Configuration

Copy `.env.example` to `.env` to customize settings:

| Variable | Default | Description |
|---|---|---|
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j Bolt URI |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | `repolens_dev_password` | Neo4j password |
| `LLM_BASE_URL` | `http://localhost:8000/v1` | OpenAI-compatible `/v1` endpoint |
| `LLM_API_KEY` | `not-needed` | Bearer token for LLM endpoint |
| `LLM_MODEL` | `meta-llama/Llama-3.1-8B-Instruct` | Model ID for chat & impact summaries |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Sentence-Transformers embedding model |
| `EMBEDDING_DEVICE` | `cpu` | Device (`cpu`, `cuda`, etc.) |
| `MAX_REPO_SIZE_MB` | `500` | Max `.zip` upload size |
| `MAX_FILE_SIZE_KB` | `512` | Max scanned file size |
| `MAX_FILES` | `10000` | Max files indexed per repository |
| `CORS_ORIGINS` | `["http://localhost:5173","http://localhost:3000"]` | Allowed CORS origins |
| `BLOOD_BRAIN_BIN` | `brain/repolens-brain.exe` | Optional path override for Blood sidecar |

---

## MCP Server

Connect Claude Desktop, Cursor, or any MCP client over `stdio`:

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

Or run standalone over SSE (port `8081` by default):

```bash
cd backend
python -m app.mcp.server --transport sse
```

| Tool | Purpose |
|---|---|
| `list_repositories` | List registered and indexed repositories |
| `search_code` | Hybrid semantic, keyword, and graph search across functions and config/doc chunks |
| `get_symbol` | Inspect signature, docstring, source, callers, and callees |
| `trace_dependencies` | Trace callers, callees, and multi-hop call paths |
| `impact_analysis` | Blast radius, affected files/tests, and call-path Git hotspots (`commit_limit`) |
| `git_hotspots` | Most frequently changed Python functions over the last `N` commits |
| `explain_architecture` | Summarize repository files, classes, and function topology |

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `GET` | `/health/neo4j` | Neo4j connectivity check |
| `GET` | `/health/llm` | LLM endpoint connectivity check |
| `POST` | `/api/repositories` | Register local directory or clone Git URL (`--depth 100`) |
| `POST` | `/api/repositories/upload` | Upload and register a `.zip` archive |
| `GET` | `/api/repositories` | List registered repositories |
| `GET` | `/api/repositories/{id}` | Get repository metadata |
| `GET` | `/api/repositories/{id}/status` | Get indexing status and counts |
| `DELETE` | `/api/repositories/{id}` | Delete repository from local store and Neo4j |
| `POST` | `/api/repositories/{id}/ingest` | Scan, parse, build graph, and compute embeddings |
| `GET` | `/api/repositories/{id}/files` | List indexed file paths |
| `GET` | `/api/repositories/{id}/files/{file_path}` | Get file contents, type/language metadata, and AST entities |
| `GET` | `/api/repositories/{id}/symbols?query=` | List/fuzzy-search classes, functions, and methods |
| `GET` | `/api/repositories/{id}/graph?focus=&limit=` | Get subgraph nodes & edges for visualization |
| `GET` | `/api/repositories/{id}/hotspots?commits=50&limit=10` | Most-changed Python functions over the last `N` commits |
| `POST` | `/api/repositories/{id}/search` | Hybrid search across code, configs, and docs |
| `POST` | `/api/repositories/{id}/chat` | Grounded Q&A with `[file_path:start-end]` citations |
| `POST` | `/api/repositories/{id}/impact` | Blast-radius analysis + Git hotspots (`commit_limit`) |

---

## Project Layout

```text
RepoLens/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI endpoints
│   │   ├── core/           # Config, deterministic IDs, local RepoStore & call graph
│   │   ├── embeddings/     # Sentence-Transformers embedder
│   │   ├── graph/          # Neo4j client, schema, batched ingester, Cypher queries
│   │   ├── ingestion/      # File scanner & ingestion pipeline (Python + configs/docs)
│   │   ├── llm/            # OpenAI-compatible / vLLM client & prompts
│   │   ├── mcp/            # FastMCP server (7 tools)
│   │   ├── parser/         # Python AST parser, call extractor, Pydantic models
│   │   ├── retrieval/      # Semantic, keyword, graph & hybrid search
│   │   └── services/       # Chat (RAG), impact analysis, Git history, Blood bridge
│   ├── tests/              # Unit & Neo4j integration tests
│   ├── Dockerfile
│   └── pyproject.toml
├── brain/                  # Optional Blood native CLI sidecar (fuzzy, graph, git)
│   ├── main.blood
│   ├── package.blood
│   └── package.lock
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

## Testing & Quality Checks

```bash
cd backend
ruff check app tests
pytest -v tests/unit
```

```bash
cd frontend
npm run build
```

---

## Roadmap

- [x] GitHub Actions CI workflow (ruff, pytest, tsc/vite build)
- [ ] Tree-sitter parsing for TypeScript/JavaScript, Go, Java, and Rust
- [ ] Replace flat `.repolens_data/` JSON storage with SQLite (`bsqlite`) + Roaring bitmaps
- [ ] Native Blood `pkg/git` + `pkg/diff` hunk mapping to remove the `git log -U0` subprocess
- [ ] Incremental re-indexing on file watch events instead of full repo scans

---

## Contributing & Security

Issues and pull requests are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup and guidelines, and [SECURITY.md](SECURITY.md) for reporting security issues.

1. Fork the repository
2. Create a branch (`git checkout -b feat/your-change`)
3. Run `ruff check app tests`, `pytest -v tests/unit`, and `npm run build`
4. Open a pull request at [GitHub Pull Requests](https://github.com/RanbeerReddy/RepoLens/pulls)

---

## License

Licensed under the [Apache-2.0 License](LICENSE).

---

<div align="center">
  <a href="https://github.com/RanbeerReddy/RepoLens/stargazers"><strong>⭐ Star RepoLens on GitHub if you find it useful!</strong></a>
</div>
