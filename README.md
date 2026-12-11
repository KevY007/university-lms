# UniLMS (ULMS)

UniLMS is a learning management system for schools, tuition academies, colleges, training centres and independent
tutors. One deployment hosts many institutions, each completely separate from the others, and every institution gets
courses, timetables, assessments, a course chatroom and an AI tutor that answers only from the teacher's own material.

It is built to run on free tiers: a FastAPI backend, a Next.js frontend, PostgreSQL, and free-tier Groq and Google AI
Studio keys for the AI features, with automatic fallback between them.

- Product intent: [PRODUCT.md](PRODUCT.md) · Visual system: [DESIGN.md](DESIGN.md) · Full documentation: [docs/](docs/README.md)
- Status: working base, actively reshaped. No customers, benchmarks or pricing exist; none are claimed here.

## How it is organised: many institutions, one platform

```
Platform admin ── runs the deployment: creates, suspends and deletes institutions, sets limits and add-ons
   └── Institution (a school, academy or tutor studio) ── its own users, courses, rooms, files, AI index, settings
          ├── Admin     manages the institution: members, rooms, courses, settings
          ├── Teacher   teaches courses (stored as role "Faculty" in the API)
          └── Student   enrols in courses and studies
```

Every person belongs to exactly one institution. Nothing an institution creates is visible to another, enforced
inside the database layer and not only in the routes. The platform admin has no institution of its own and sees an
institution's data only by deliberately entering it (an audited, one-hour support session). Details:
[docs/multi-tenancy.md](docs/multi-tenancy.md).

## What it does

**Platform admin**
- Create institutions (with their first admin), edit them, suspend and reactivate them, delete them (suspended first, slug typed to confirm).
- Set per-institution limits (maximum members, daily AI calls, AI on/off) and plan label.
- Switch add-ons on per institution (currently *Handwriting verification*), and allow or block self-serve institution signup.
- Platform overview and a platform audit log; enter an institution for support (every write is audited).

**Institution admin**
- Members: create, edit, change role, deactivate, reset password (one-time temporary password), invite by link, bulk-import from CSV with a mandatory dry run. The last active admin cannot be removed.
- Courses, rooms and timetable with clash detection, teacher assignment, enrolment, semester and registration window.
- Settings: name, logo, time zone, contact email, AI switch, usage against the quota, CSV exports (members, enrolments, grades, activity log).
- Activity log, teacher reviews (moderation and disputes), institution insights (seats, marking backlog, active users, room use, AI use).

**Teacher**
- Upload course material, build quizzes and assignments by hand or with AI (AI output is a draft until published), grade, post announcements, run the course chatroom (pins, polls), set a class meeting link.
- Course insights: grade spread, students to check in on (with reasons), hardest quiz questions, tutor topics the material does not cover.
- Typed-document plagiarism check between submissions to the same assignment.

**Student**
- Join courses (admin enrolment or self-registration while open), see the timetable, submit work, take quizzes, chat with the course.
- AI tutor that answers from the course PDFs with citations and says so when the answer is not in the material; ungraded AI practice quizzes.
- Progress view against an anonymous class average, notifications, global search.

**Everyone:** change own password, profile, search (`Ctrl/Cmd+K`), notifications.

**Add-on (off by default): Handwriting verification.** Students enrol 3–5 handwriting photos (photos that fail the quality gate, for example under 5 % ink, are rejected with reasons; passing photos are approved automatically and an admin can reject them later); handwritten submissions are
checked against them and routed to teacher review. It flags for human review; it is not proof. Only the platform admin can enable it for an institution (the **Add-ons** section of the institution page in the platform console), and its pages and form options are hidden for institutions without it.
*Known limitation:* the handwriting settings page (thresholds, auto-analyse, minimum samples) stores values per institution but the backend does not read them yet, as in the original project. Per-student adaptive thresholds decide the result and the 3-approved-samples requirement is fixed in the code. See [docs/handwriting-verification.md](docs/handwriting-verification.md).

## Quick start (local development)

Prerequisites: Python 3.12+, [uv](https://docs.astral.sh/uv/) (`pip install uv`), Node 20+ with npm, and PostgreSQL (tested on 16) with the
`vector` extension available (the `pgvector/pgvector:pg16` Docker image works). Free Groq and Google AI Studio keys are
needed only for the AI features.

```bash
docker run -d --name unilms-pg -e POSTGRES_USER=unilms -e POSTGRES_PASSWORD=unilms -e POSTGRES_DB=unilms \
  -p 5432:5432 pgvector/pgvector:pg16

cp backend/.env.example backend/.env     # set DATABASE_URL, SECRET_KEY, REFRESH_SECRET_KEY, GROQ_API_KEY, GEMINI_API_KEY
cp frontend/.env.example frontend/.env
cd frontend && npm install && cd ..

./start.sh        # macOS / Linux: backend :8000 + frontend :3000
start.cmd         # Windows: two terminal windows
```

Minimal `backend/.env` for local work:

```
DATABASE_URL="postgresql://unilms:unilms@127.0.0.1:5432/unilms"
SECRET_KEY="<openssl rand -hex 32>"
REFRESH_SECRET_KEY="<openssl rand -hex 32>"
STORAGE_PROVIDER="local"
USE_PGVECTOR="false"
ALLOWED_ORIGINS="http://localhost:3000"
GROQ_API_KEY="gsk_..."
GEMINI_API_KEY="..."
```

The backend applies migrations on every start. Open http://localhost:3000 (API docs at http://127.0.0.1:8000/docs).
On Windows use `127.0.0.1` for the API: `localhost` can add about two seconds to every request.

**Development-only logins** (created automatically when `ENVIRONMENT=development`; nothing is created in production):

| Account | Email | Password | Where |
|---|---|---|---|
| Platform admin | `platform@unilms.local` | `platform` | `/platform` console |
| Admin of the "Default Institution" | `admin@admin.com` | `admin` | institution Home |

### Demo data

```bash
cd backend
uv run python -m app.seeders.demo                 # three fictional institutions, ~2 minutes with PDF indexing
uv run python -m app.seeders.demo --only quill --no-index --no-files   # one institution, a few seconds
```

It creates ten weeks of realistic activity (submissions, grades, quiz attempts, tutor chats, announcements, reviews) and
real course PDFs the tutor can answer from. All demo accounts use the password `DemoPass123!`.

| Institution | Admin | Example teacher | Example student | Notes |
|---|---|---|---|---|
| Riverside Academy (`riverside`) | `admin@riverside.demo` | `daniel.haider@riverside.demo` | `saad.ahmed@riverside.demo` | private school, 10 courses; handwriting add-on on |
| Beacon Tuition Centre (`beacon`) | `admin@beacon.demo` | `kabir.gupta@beacon.demo` | `hira.demir@beacon.demo` | O/A Levels, AI quota 120/day, class links |
| Quill & Compass Tutors (`quill`) | `admin@quill.demo` | `esi.romero@quill.demo` | `tunde.aziz@quill.demo` | small studio, 60-member cap, typed-plagiarism course |

The command refuses to run with `ENVIRONMENT=production` unless `--force` is given. All names are fictional.

## Configuration

Backend variables live in `backend/.env` (see `backend/.env.example`); frontend variables in `frontend/.env`.

**Required**

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | none (the backend will not start) | PostgreSQL URL. With Supabase use the *session pooler* (port 5432), not the transaction pooler. |
| `SECRET_KEY` / `REFRESH_SECRET_KEY` | empty | JWT signing keys. Generate with `openssl rand -hex 32`. Use different values. |
| `ALGORITHM` | `HS256` | JWT algorithm. |
| `ACCESS_TOKEN_EXPIRE_DAYS` | `1` in code (`30` in `.env.example`) | Access-token lifetime. |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `30` in code (`45` in `.env.example`) | Refresh-token lifetime. |
| `ALLOWED_ORIGINS` | localhost ports 3000, 3001, 8080 | Comma-separated CORS allow-list. Wildcards do not work with credentials. |
| `ENVIRONMENT` | `development` | `production` creates no default accounts, mounts no SQLAdmin, hides error details, and defaults signup off. |

**AI** (set at least one key; with both, a rate limit on one model falls back to the other)

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | none | Groq key (tutor chat, fast checks, voice transcription, generation fallback). |
| `GEMINI_API_KEY` | none | Google AI Studio key (generation, handwriting OCR, tutor fallback). |
| `LLM_CHAT_MODELS` | `groq:qwen/qwen3.8-27b,gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-20b` | Ordered `provider:model` list for tutor chat. |
| `LLM_GENERATION_MODELS` | `gemini:gemini-3.5-flash,groq:openai/gpt-oss-120b,gemini:gemini-3.5-flash-lite` | Quiz, assignment and exam generation. |
| `LLM_FAST_MODELS` | `groq:openai/gpt-oss-20b,gemini:gemini-3.5-flash-lite,groq:qwen/qwen3.8-27b` | Short checks and summaries. |
| `LLM_VISION_MODELS` | `gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite,gemini:gemini-3.5-flash` | Image-to-text for handwriting OCR (Gemini only). |
| `AI_CHAT_PER_MINUTE` | `12` | Per-user tutor requests per minute (`0` disables). |
| `AI_GENERATE_PER_MINUTE` | `6` | Per-user generation requests per minute. |
| `AI_PRACTICE_PER_MINUTE` | `6` | Per-user practice-quiz requests per minute. |
| `AI_FEEDBACK_PER_MINUTE` | `10` | Per-user AI feedback/review summaries per minute. |

**Storage and retrieval**

| Variable | Default | Meaning |
|---|---|---|
| `STORAGE_PROVIDER` | `local` | `local` (files under `backend/data/`) or `supabase`. |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` / `SUPABASE_BUCKET` | none / none / `files` | Needed when `STORAGE_PROVIDER=supabase`. The service key is a server secret. |
| `USE_PGVECTOR` | `false` | `true` stores tutor embeddings in Postgres (pgvector); `false` uses ChromaDB on disk. |
| `EMBED_BASE_DIR` | `data/embeddings` | ChromaDB directory when `USE_PGVECTOR=false`. |

**Platform**

| Variable | Default | Meaning |
|---|---|---|
| `PLATFORM_ADMIN_EMAIL` / `PLATFORM_ADMIN_PASSWORD` | none | Creates the platform admin on startup (idempotent). Required in production; without them `/platform` is unreachable. |
| `ALLOW_INSTITUTION_SIGNUP` | `true` in development, `false` in production | Lets a school register itself. A platform admin can override it at runtime. |
| `PORT` | `8000` (`7860` in Docker) | Port used by `start.sh` and the Dockerfile. |

**Test and operations switches:** `IP_LIMITS_DISABLED=1` turns off per-IP limits on login, signup and invites (tests and load checks only); `MIGRATION_TEST_ADMIN_URL` enables the Postgres migration tests.

**Frontend** (`frontend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | Backend base URL, baked into the bundle at build time. |
| `NEXT_PUBLIC_SITE_URL` | `http://localhost:3000` | Public frontend URL for social-preview links. |

## Tests

```bash
cd backend
uv sync --group dev
uv run pytest -q                                   # SQLite-backed suite (needs backend/.env to exist)
MIGRATION_TEST_ADMIN_URL=postgresql://user:pass@127.0.0.1:5432/postgres uv run pytest -q   # also runs the real-Postgres tests
uv run python scripts/e2e_tenant_attack.py http://127.0.0.1:8000 platform@unilms.local platform   # cross-institution attack run against a throwaway server
cd ../frontend && npx tsc --noEmit && npm run build
```

More in [docs/development.md](docs/development.md).

## Repository layout

```
backend/    FastAPI + SQLAlchemy + Alembic (Python 3.12, uv)
  app/api/routers/    HTTP routes          app/api/functions/   business logic
  app/core/           tenancy, auth guards, LLM layer, storage, throttling, add-ons
  app/models/         tables               app/schemas/         request/response models
  app/seeders/        admin bootstrap and the demo-data command
  alembic/            migrations (single head)       scripts/   docs generator, tenant attack script
  tests/              pytest suite
frontend/   Next.js 15 (App Router), React 19, Tailwind CSS 4
docs/       documentation (index in docs/README.md)
deploy.sh   one-command deploy to Supabase + Hugging Face Space + Vercel
```

## Documentation

[Architecture](docs/architecture.md) · [Multi-tenancy](docs/multi-tenancy.md) · [Roles and permissions](docs/roles-and-permissions.md) ·
[Data model](docs/data-model.md) · [AI](docs/ai.md) · [Handwriting verification](docs/handwriting-verification.md) ·
[Insights](docs/insights.md) · [API reference](docs/api.md) · [Deployment](docs/deployment.md) · [Development](docs/development.md) ·
[Changes from the original](docs/changes-from-original.md)

## Origin and what changed

UniLMS is a public, standalone derivative of a private learning-management project, `uniwise-base`
(https://github.com/Mahad-lab/uniwise-base; the repository is private, so the link may not open). It does not track
that project. In short: the original's core LMS (roles, courses, rooms, timetable, content, assignments, quizzes,
chatroom, plagiarism check, feedback, reviews, audit log, handwriting verification) was kept and hardened; the
product was rebranded and redesigned; and multi-institution hosting, platform and institution admin controls, add-ons, a cited
AI tutor, a draft-and-approve flow for AI content, practice quizzes, announcements, insights, search, notifications, meeting links,
a demo-data command and a provider-agnostic AI layer were added. The full, file-level account is in
[docs/changes-from-original.md](docs/changes-from-original.md).

## License

This repository has no license file yet, so all rights are reserved by the authors until one is added. A licence choice
is pending; until then the code is visible but not licensed for reuse.
