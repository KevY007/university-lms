# University LMS

An LMS with built-in AI tooling (chatbot, quiz and assignment generation) and
academic-integrity features (handwriting forensics, OCR, plagiarism detection).

    backend/     FastAPI + SQLAlchemy + Alembic
    frontend/    Next.js 15 (App Router)

Deployment is covered separately in `deploy.md`. This file is about running it locally.

## Requirements

- Python 3.12+
- uv — `pip install uv`
- Node 20 LTS and npm (Next 15 + React 19 need at least 18.18)
- A Postgres database. The backend will not start without `DATABASE_URL`.
  A free Supabase project is the easiest way to get one.

## Setup

    cp backend/.env.example backend/.env
    cp frontend/.env.example frontend/.env
    cd frontend && npm install && cd ..

Fill in `backend/.env` (see the key list below), then start both services:

    ./start.sh      # macOS / Linux
    start.cmd       # Windows, opens two terminals

Backend on http://localhost:8000 (API docs at `/docs`), frontend on http://localhost:3000.

To run them separately:

    cd backend && ./start.sh      # installs deps, applies migrations, serves :8000
    cd frontend && npm run dev    # serves :3000

## Migrations

    cd backend
    ./migrate.sh                                        # apply pending
    ./migrate.sh revision --autogenerate -m "message"   # create a new one

`backend/start.sh` already runs `alembic upgrade head` on every start, so you only
need this when creating migrations.

## Tests

    cd backend && uv sync --group dev && uv run pytest

Tests use in-memory SQLite and never touch your database, but importing the app
requires `backend/.env` to exist with a syntactically valid `DATABASE_URL`.

## Keys

`backend/.env`

| Key | What it controls |
|---|---|
| `DATABASE_URL` | Postgres connection string. Required — the backend will not boot without it. From Supabase: Settings → Database → Session pooler, **port 5432** (not 6543). |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co`. Only used when `STORAGE_PROVIDER=supabase`. |
| `SUPABASE_SERVICE_KEY` | `service_role` JWT (Settings → API). Full read/write on storage — never expose it to the browser. |
| `SUPABASE_BUCKET` | Storage bucket name. `files`. |
| `STORAGE_PROVIDER` | `supabase` or `local`. `local` keeps uploads in `backend/data/` and needs no Supabase Storage. |
| `USE_PGVECTOR` | `true` uses Supabase pgvector for chatbot retrieval; `false` falls back to local ChromaDB. Use `false` locally. |
| `SECRET_KEY` | Signs access tokens. Generate with `openssl rand -hex 32`. |
| `REFRESH_SECRET_KEY` | Signs refresh tokens. Generate the same way. |
| `ALGORITHM` | JWT algorithm. `HS256`. |
| `ACCESS_TOKEN_EXPIRE_DAYS` | Access-token lifetime in days. `30`. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh-token lifetime in days. `45`. |
| `GROQ_API_KEY` | Powers the chatbot, AI assistant, and quiz/assignment generation. https://console.groq.com/keys |
| `GEMINI_API_KEY` | Gemini vision — reads handwriting for the forensics OCR step. https://aistudio.google.com/apikey |
| `ALLOWED_ORIGINS` | CORS allow-list, comma separated. Must include `http://localhost:3000` for local dev. No wildcards. |
| `ENVIRONMENT` | `development` registers the sqladmin views; `production` skips them. |

`frontend/.env`

| Key | What it controls |
|---|---|
| `NEXT_PUBLIC_API_URL` | Backend base URL — `http://localhost:8000` locally. Baked into the bundle at build time, so rebuild after changing it. |
| `NEXT_PUBLIC_SITE_URL` | Public URL of the frontend, used for social-preview (Open Graph / Twitter) links. Optional — defaults to `http://localhost:3000`. |

## Running without Supabase

Set `STORAGE_PROVIDER=local` and `USE_PGVECTOR=false` to run with local file storage
and ChromaDB instead. You still need a Postgres `DATABASE_URL`.

## Default login

On first boot, if no admin exists, one is seeded automatically:
`admin@admin.com` / `admin`. Change it before exposing the app to anyone —
there is no self-registration, so all other accounts are created by an admin.
