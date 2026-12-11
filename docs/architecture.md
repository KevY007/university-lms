# Architecture

UniLMS is two deployable pieces plus a database.

```
 Browser ──────────────► Next.js frontend (frontend/)         static pages + client-side fetches
    │  HTTPS, JSON, WebSocket
    ▼
 FastAPI backend (backend/) ──► PostgreSQL (SQLAlchemy, Alembic; pgvector optional)
    │           │
    │           ├──► Storage: local disk (backend/data/) or Supabase Storage bucket
    │           ├──► Vector store: ChromaDB on disk, or pgvector tables in the same Postgres
    │           └──► LLM providers over HTTPS: Groq, Google AI Studio (Gemini)
    └── background work runs inside the same process (FastAPI BackgroundTasks)
```

There is no queue, cache or worker service. Anything that needs more than one backend process (WebSocket rooms,
rate limits, model cooldowns) is held in memory per process; see [Scaling limits](#scaling-limits).

## Backend

Layout (`backend/app/`):

| Path | Role |
|---|---|
| `main.py` | Builds the app, registers exception handlers, runs the seeders once at start-up. |
| `core/modules.py` | Middleware (impersonation audit, session, CORS) and router registration; mounts SQLAdmin only when `ENVIRONMENT=development`. |
| `api/routers/main_router.py` | Mounts every router under a router-level `tenant_path_guard` dependency. |
| `api/routers/*.py` | HTTP and WebSocket routes, one module per area. |
| `api/functions/*.py` | Business logic called by the routers (auth, courses, assignments, insights, members, institution, plagiarism, handwriting...). |
| `core/tenancy.py`, `path_guard.py` | Multi-institution isolation ([multi-tenancy.md](multi-tenancy.md)). |
| `core/llm.py`, `ai_access.py`, `throttle.py` | LLM provider layer, per-institution AI gates, rate limits ([ai.md](ai.md)). |
| `core/addons.py` | Add-on registry and the `require_addon` gate. |
| `core/storage.py` | Storage providers (local, Supabase) with per-institution key prefixes. |
| `core/viewer.py`, `visibility.py` | Request-scoped viewer (meeting-link visibility) and draft-visibility helpers. |
| `models/`, `schemas/` | SQLAlchemy tables ([data-model.md](data-model.md)) and Pydantic models. |
| `utils/` | AI generators, embedding store, text/PDF helpers, the handwriting pipeline, audit logging. |
| `seeders/` | `admin_seeder.py` (account bootstrap), `demo.py` (demo data command). |

### Request flow

1. `get_db` opens a session that starts **fail-closed**: tenant tables read as empty until the caller is authenticated.
2. The router-level `tenant_path_guard` authenticates the bearer token (if any), scopes the session to the caller's
   institution and checks every resource id in the URL (`course_id`, `assignment_id`, ...) through that scoped session.
   An id from another institution gives `404 "<Thing> not found"` before any handler runs.
3. The route's own dependency (`get_current_user`, `get_current_user_any` or `get_platform_admin`) validates the token
   again and returns the user. `RoleChecker([...])` rejects other roles with `403`; add-on routes additionally depend
   on `require_addon(key)`.
4. The handler enforces per-resource rules (own course, own submission, drafts hidden from students) and writes an
   audit entry for sensitive actions. All ORM queries are filtered by institution automatically.
5. Unhandled errors return `{"detail": "Internal server error"}` (with the exception text only in development).

### Authentication

- `POST /auth/login` (form `username`, `password`, optional `?institution=<slug>`) returns an access token, a refresh
  token, `must_change_password` and `is_platform_admin`. Wrong credentials, unknown emails and a wrong institution
  slug all give the same `401`, and the login path burns comparable time for unknown emails.
- Tokens are JWTs (`HS256` by default) signed with `SECRET_KEY` (access) and `REFRESH_SECRET_KEY` (refresh). Claims:
  `id`, `email`, `role`, `institution_id`; support sessions add `impersonator_id`. A token whose `institution_id` no longer
  matches the database row is rejected.
- Passwords are hashed with bcrypt (passlib). Deactivated users and suspended institutions get `403` on login and on live tokens.
- Browsers send `Authorization: Bearer`. Media elements and WebSockets cannot set headers, so `/course-uploads/{id}/stream/`,
  `/api/files/...` and `/chatroom/{course_id}/ws` also accept `?token=`.
- The frontend keeps the access token in `localStorage` (`auth_token`). That is simple but exposed to any script that runs
  on the page, so keep the frontend free of untrusted scripts.
- `POST /auth/refresh` exchanges a refresh token for a new access token and records `last_login_at`.
- Platform admins use the same login. Their tokens work only on `/platform/*`, `/users/me/` and `/auth/*`; to look inside an
  institution they request a support token (`POST /platform/institutions/{id}/enter`), valid for 60 minutes.

### Background work

Uploads of course-material PDFs, assignment submissions that need analysis, and tutor indexing use FastAPI
`BackgroundTasks` and run in the same process after the response is sent:

| Trigger | Work |
|---|---|
| Upload a PDF flagged as course material | Chunk (1000 characters, 150 overlap) and embed with `sentence-transformers/all-mpnet-base-v2`; store in pgvector or ChromaDB. |
| Submit to an assignment with the typed-plagiarism check on | Extract text (`.txt`, `.docx`, `.pdf`), compare with earlier submissions to the same assignment (TF-IDF cosine). |
| Submit to an assignment with handwriting verification on (add-on) | Enhance the image, OCR, plagiarism, writer verification; progress is stored on the submission. |

Jobs run on a tenant-scoped session derived from the object they process. They are not durable: a restart drops work
in progress (a lazily-built tutor index is rebuilt on first question; a submission can be re-analysed by a teacher).
`utils/task_manager.py` lets a deleted submission cancel its running analysis.

### Storage

`core/storage.py` exposes one interface with two providers selected by `STORAGE_PROVIDER`:

- `local`: files under `backend/data/` (relative key `data/<key>` stored in the database).
- `supabase`: a private bucket (`SUPABASE_BUCKET`, default `files`) reached with the service-role key; the backend
  downloads to a local cache to read a file and redirects browsers to short-lived signed URLs.

New uploads are keyed `i<institution_id>/...` so an institution's files share a prefix (used to delete them with the
institution). Older keys without the prefix remain valid. `/api/files/{path}` requires a token and checks that the file
belongs to the caller's institution.

### Retrieval store

Each PDF course material has its own collection (`file_<upload_id>`). With `USE_PGVECTOR=true` collections live in the
database (`langchain-postgres`, the `vector` extension is enabled by a migration); otherwise ChromaDB stores them under
`EMBED_BASE_DIR`. Embeddings are computed locally (no API key and no quota), 768-dimensional. Details in [ai.md](ai.md).

### Real-time chat

`WS /chatroom/{course_id}/ws?token=<jwt>` carries the course chatroom. The server validates the token, scopes to the
user's institution, and checks the room: the course must exist in that institution, students must be enrolled, and only that
course's own teacher or an institution admin may join (the REST chatroom routes apply the same rule). Client frames: `message`, `announcement` (teacher/admin), `file`, `typing`. Server frames:
`message`, `announcement`, `typing`, `delete`, `pin`, `poll_update`, `user_joined`, `user_left`, `error`. History,
deleting, pinning and polls also have REST routes under `/chatroom`.

### Seeding and bootstrap

`DatabaseSeeder.run()` runs when the app starts. It creates the platform admin (from `PLATFORM_ADMIN_EMAIL` /
`PLATFORM_ADMIN_PASSWORD`, or the development fallback) and, in development only, the "Default Institution" with its
`admin@admin.com` admin. Migrations are run separately (`alembic upgrade head`) by `start.sh`, `migrate.sh` and the
Docker `CMD`.

### Error and security headers

CORS allows the origins in `ALLOWED_ORIGINS` with credentials; error responses repeat the CORS headers so browsers can
read them. Per-IP limits protect login (30/min), institution signup (5/hour), invite acceptance (20/min) and the public
branding endpoints (120/min). Per-user AI limits are described in [ai.md](ai.md).

## Frontend

Next.js 15 (App Router, Turbopack in development), React 19, Tailwind CSS 4, Redux Toolkit for the signed-in user,
Formik for forms, Chart.js for charts. Conventions are in [development.md](development.md) and [../DESIGN.md](../DESIGN.md).

- `frontend/src/lib/api.ts` is the API client: one function per endpoint, `ApiError` with `status`, `retryAfter`
  and server `detail`, token handling, support-session helpers.
- `frontend/src/lib/tenancy.ts` holds institution branding helpers; `_lib/addons.ts` and `_components/AddonGate.tsx`
  hide add-on features when the institution lacks them.
- `_components/AppShell.tsx` does authentication, route guards, branding, the support-mode banner, search and the
  notification bell. It has two areas: `app` (inside an institution) and `platform` (the operator console).
- Pages: `/login`, `/i/[slug]` (branded login), `/signup`, `/accept-invite`, `/change-password`; `/dashboard` (Home per role);
  `/courses`, `/courses/[courseId]` (tabs: Overview, Materials, Work, Tutor or Coach, Chat, Insights or Progress),
  assignment, quiz, gradebook and chatroom pages; `/schedule`, `/users` (Members), `/profile`; admin pages under
  `/dashboard/admin/*`; handwriting pages under `/dashboard/forensics`, `/dashboard/handwriting` and two admin pages (add-on only);
  `/platform/*` for the platform console.

## Scaling limits

Facts about the current design, not promises:

- WebSocket rooms, AI rate limits, per-IP limits and LLM model cooldowns live in process memory. Run **one backend
  process** (the Docker image does) or accept per-process limits and rooms that do not span processes.
- Background jobs are in-process and not retried after a restart.
- Local storage and ChromaDB are single-node. For more than one node use Supabase storage and `USE_PGVECTOR=true`.
- Insights are computed on demand from SQL aggregates (about 100–160 ms for a 67-member institution in testing); there is no caching layer.
- Free-tier LLM limits bound how many students can use AI at once (see [ai.md](ai.md)).
