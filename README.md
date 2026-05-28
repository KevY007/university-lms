# UniWise

LMS with built-in AI tooling (chatbot, content generation) and academic-integrity features (handwriting forensics, plagiarism detection, OCR).

## Quick links

- **Deploy guide** → [`DEPLOYMENT.md`](DEPLOYMENT.md) — free-tier production on Vercel + Hugging Face Spaces + Supabase.
- **Per-feature documentation** → [`documentation/`](documentation/README.md) — technical docs for developers, user docs for students / faculty / admins.

## Layout

```
backend/         FastAPI app + alembic migrations + Dockerfile
frontend/        Next.js 15 app (App Router)
documentation/   Per-feature technical + user docs
DEPLOYMENT.md    Production deploy guide
start.sh / .cmd  Launch backend + frontend together for local dev
```

## Local development

Prereqs: Python 3.12, `uv` (`pip install uv`), Node + npm, populated `backend/.env` and `frontend/.env`.

```bash
# From the repo root
./start.sh        # POSIX
start.cmd         # Windows (opens two terminals)
```

Or run each side independently:

```bash
cd backend && ./start.sh    # FastAPI on :8000 (runs alembic upgrade head first)
cd frontend && npm run dev  # Next.js on :3000
```

Backend uses Supabase Postgres (DB + Storage + pgvector) by default in production. For local dev you can run with `STORAGE_PROVIDER=local` and `USE_PGVECTOR=false` to use a local filesystem and ChromaDB fallback; see [`backend/.env.example`](backend/.env.example) for each variable's source.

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

## Common issue

If port 3000 is busy, Next.js auto-tries another port. To free 3000: `npx kill-port 3000`.
