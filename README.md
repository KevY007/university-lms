# UniWise

LMS with built-in AI tooling (chatbot, content generation) and academic-integrity features (handwriting forensics, plagiarism detection, OCR).

## Quick links

- **Deploy guide** → [`DEPLOYMENT.md`](DEPLOYMENT.md) — free-tier production on Vercel + Hugging Face Spaces + Supabase.
- **One-shot deploy scripts** → [`DEPLOY-SCRIPT.md`](DEPLOY-SCRIPT.md) — `deploy.sh` / `deploy.ps1` automate the whole guide.
- **Per-feature documentation** → [`documentation/`](documentation/README.md) — technical docs for developers, user docs for students / faculty / admins.

## Layout

```
backend/            FastAPI app + alembic migrations + Dockerfile
frontend/           Next.js 15 app (App Router)
documentation/      Per-feature technical + user docs
DEPLOYMENT.md       Production deploy guide (manual path + reference values)
deploy.sh/.ps1/.bat One-shot production deploy (docs: DEPLOY-SCRIPT.md)
start.sh / .cmd     Launch backend + frontend together for local dev
```

## Local development

Prereqs: Python 3.12, `uv` (`pip install uv`), Node + npm.

One-time setup:

```bash
cp backend/.env.example backend/.env      # then fill in the values
cp frontend/.env.example frontend/.env    # NEXT_PUBLIC_API_URL=http://localhost:8000
cd frontend && npm install && cd ..
```

> **A Postgres `DATABASE_URL` is required even for local dev** — the backend refuses to boot without one, and `start.sh` runs `alembic upgrade head` against it (migrations enable the pgvector extension). A free Supabase project works; point the session-pooler URL at it.

Then:

```bash
# From the repo root
./start.sh        # POSIX
start.cmd         # Windows (opens two terminals)
```

Or run each side independently:

```bash
cd backend && ./start.sh    # FastAPI on :8000 (runs alembic upgrade head first, uv sync included)
cd frontend && npm run dev  # Next.js on :3000
```

Production uses Supabase for everything (DB + Storage + pgvector). For local dev you can set `STORAGE_PROVIDER=local` and `USE_PGVECTOR=false` to use the local filesystem and a ChromaDB fallback — the Postgres requirement above still applies. See [`backend/.env.example`](backend/.env.example) for where each value comes from.

## Database migrations

```bash
# Apply pending migrations
cd backend && ./migrate.sh           # POSIX
backend\migrate.cmd                  # Windows

# Create a new revision after model changes
./migrate.sh revision --autogenerate -m "describe change"
```

## Tests

```bash
cd backend
uv sync --group dev
uv run pytest
```

Tests run against in-memory SQLite and never touch your database, but collection imports the app — so `backend/.env` must exist with a syntactically valid `DATABASE_URL` (any Postgres URL string will do).

## Common issue

If port 3000 is busy, Next.js auto-tries another port. To free 3000: `npx kill-port 3000`.
