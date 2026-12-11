# University LMS

A learning management system with built-in AI tooling (course chatbot, quiz and assignment
generation) and typed-document plagiarism detection.

This is a public, standalone fork of [uniwise-base](https://github.com/Mahad-lab/uniwise-base),
a private final-year project, published as a base for separate projects and features. It is
not kept in sync with the original and is not meant for pull requests back to it. Full commit
history is preserved.

## What was stripped from the original

- **Handwriting recognition and forensics.** The writer-verification pipeline, handwriting
  OCR, baseline enrollment, forensic review pages and their admin settings were removed.
  The tables are dropped by migration `a9b8c7d6e5f4`.
- **Branding.** The original product name, logos and demo/presentation material were removed.
  The logos in `frontend/public/` are neutral placeholders — replace them with your own.

Typed-document plagiarism detection (TF-IDF similarity between submissions to the same
assignment) is kept.

## Features

- **Roles:** Admin, Faculty and Student, with role-based access throughout. All accounts are
  created by an admin.
- **Courses:** course catalog, prerequisites, schedules with room and time clash detection, an
  admin-managed room registry, semester configuration, and student course registration (with a
  toggle to open and close registration).
- **Course content:** document, video, audio and image uploads; weekly roadmaps parsed from a
  course outline; learning-objective tracking; comments on media.
- **Assessment:** assignments with file submission and grading, quizzes, a gradebook, course
  analytics and a quiz plagiarism report.
- **Plagiarism check:** assignments can enable an automatic check of typed submissions
  (`.txt`, `.docx`, `.pdf`) against the other submissions to the same assignment.
- **AI assistant (faculty):** generate quizzes, assignments and exams from uploaded course
  material.
- **AI chat:** a course-aware tutor for students and a teaching coach for faculty, answering
  from retrieval over the course materials.
- **Collaboration and feedback:** per-course chatroom, teacher reviews, weekly course feedback
  and lecture feedback.
- **Administration:** audit logs, user management, semester and room configuration.

## Stack

    backend/     FastAPI, SQLAlchemy, Alembic, PostgreSQL (pgvector optional), uv
    frontend/    Next.js 15 (App Router), React 19, Tailwind CSS

AI features call Groq. File storage and the vector store can run on Supabase or fully local
(see [Running without Supabase](#running-without-supabase)).

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) — `pip install uv`
- Node 20 LTS and npm
- A PostgreSQL database. The backend will not start without `DATABASE_URL`. A free Supabase
  project is the easiest way to get one.

## Setup

    cp backend/.env.example backend/.env
    cp frontend/.env.example frontend/.env
    cd frontend && npm install && cd ..

Fill in `backend/.env` (see [Configuration](#configuration)), then start both services:

    ./start.sh      # macOS / Linux
    start.cmd       # Windows, opens two terminals

The backend runs on http://localhost:8000 (API docs at `/docs`) and the frontend on
http://localhost:3000.

To run them separately:

    cd backend && ./start.sh      # installs dependencies, applies migrations, serves :8000
    cd frontend && npm run dev    # serves :3000

## Default login

On first boot, if no admin exists, one is seeded automatically: `admin@admin.com` / `admin`.
**Change this password before exposing the app to anyone.**

## Migrations

    cd backend
    ./migrate.sh                                        # apply pending
    ./migrate.sh revision --autogenerate -m "message"   # create a new one

`backend/start.sh` already applies pending migrations on every start, so you only need this
when creating new ones.

## Tests

    cd backend && uv sync --group dev && uv run pytest

Tests use an in-memory SQLite database and never touch your real one, but importing the app
requires `backend/.env` to exist with a syntactically valid `DATABASE_URL`.

## Configuration

`backend/.env`

| Key | What it controls |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string. Required. From Supabase: Settings → Database → Session pooler, **port 5432** (not 6543). |
| `SECRET_KEY` | Signs access tokens. Generate with `openssl rand -hex 32`. |
| `REFRESH_SECRET_KEY` | Signs refresh tokens. Generate the same way. |
| `ALGORITHM` | JWT algorithm. `HS256`. |
| `ACCESS_TOKEN_EXPIRE_DAYS` | Access-token lifetime in days. `30`. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh-token lifetime in days. `45`. |
| `GROQ_API_KEY` | Powers the chatbot, AI assistant and quiz/assignment generation. https://console.groq.com/keys |
| `STORAGE_PROVIDER` | `supabase` or `local`. `local` keeps uploads in `backend/data/` and needs no Supabase Storage. |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co`. Only used when `STORAGE_PROVIDER=supabase`. |
| `SUPABASE_SERVICE_KEY` | `service_role` JWT (Settings → API). Full access to storage — never expose it to the browser. |
| `SUPABASE_BUCKET` | Storage bucket name. `files`. |
| `USE_PGVECTOR` | `true` uses pgvector for chatbot retrieval; `false` falls back to local ChromaDB. Use `false` locally. |
| `ALLOWED_ORIGINS` | CORS allow-list, comma separated. Must include `http://localhost:3000` for local dev. No wildcards. |
| `ENVIRONMENT` | `development` registers the sqladmin views; `production` skips them. |

`frontend/.env`

| Key | What it controls |
|---|---|
| `NEXT_PUBLIC_API_URL` | Backend base URL — `http://localhost:8000` locally. Baked into the bundle at build time, so rebuild after changing it. |
| `NEXT_PUBLIC_SITE_URL` | Public URL of the frontend, used for social-preview (Open Graph / Twitter) links. Optional — defaults to `http://localhost:3000`. |

## Running without Supabase

Set `STORAGE_PROVIDER=local` and `USE_PGVECTOR=false` to use local file storage and ChromaDB.
You still need a PostgreSQL `DATABASE_URL`.

## Deployment

See [`deploy.md`](deploy.md): Supabase for the database and storage, a Hugging Face Space
(Docker) for the backend, Vercel for the frontend. `deploy.sh` automates most of it.
