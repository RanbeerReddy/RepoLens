# Contributing to RepoLens

Thanks for contributing!

## Local setup

1. Fork and clone the repository.
2. Start the backend:
   ```bash
   cd backend
   pip install -e ".[dev]"
   uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
   ```
3. Start the frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

Neo4j and an LLM endpoint are optional — RepoLens runs in offline mode using `.repolens_data/` when they are unavailable.

## Before opening a PR

Run the checks for the areas you changed:

```bash
cd backend
ruff check app tests
pytest -v tests/unit
```

```bash
cd frontend
npm run build
```

If you changed `brain/` (optional Blood native sidecar):

```bash
cd brain
blood lint
blood test
blood build -o repolens-brain.exe
```

## Guidelines

- Keep PRs focused and minimal.
- Add or update unit tests for behavioral changes.
- Avoid committing local state (`.repolens_data/`, `.env`, `blood/`, compiled binaries).
