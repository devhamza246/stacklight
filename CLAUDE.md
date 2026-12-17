# stacklight
Purpose: Multi-agent RAG over your documents: cited answers, claim verification, Curator for stale/conflicting pages, simulated sending.
Stack: FastAPI + Postgres + Redis (backend/), React + Vite + TypeScript + vitest (frontend/), Docker. Node runs only in Docker.

## Commands
- Install: `cd backend && pip install --extra-index-url https://download.pytorch.org/whl/cpu -e ".[dev]"`; frontend: `make web-install`
- Run: `make dev-db`, `cd backend && .venv/bin/uvicorn app.api.main:app --port 8000`, `make web-dev` (127.0.0.1:5173); demo stack `make up`
- Test: `make test` (backend), `make web-typecheck web-test web-build` (frontend), `make e2e` (browser, stubbed LLM)
- Lint/format: `make web-typecheck`; no Python linter
- Single test: `cd backend && .venv/bin/pytest tests/<file>.py::<test> -v`

## Conventions
- Default suite skips slow model tests and browser e2e (marker e2e). Evals: `make eval` (seeded, replayable).
- After editing package.json run `make web-lock`. Versions are pinned exactly.
- e2e-screens rewrites docs/ui/screens/*.png; only run when screenshots should change.
- Deploy is manual on the server after merge: rebuild images. No auto-deploy for the frontend build.

## Never
- Let anything send or change the knowledge base without recorded human approval.
- Commit .env or install Node on the host.

Superpowers rules from the workspace CLAUDE.md apply here too.
