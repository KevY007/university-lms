# Deployment

Two supported paths:

- **A. Free-tier cloud:** database and file storage on Supabase, backend on a Hugging Face Space (Docker), frontend on Vercel.
  `deploy.sh` automates steps 2 to 5 below.
- **B. Self-hosted:** your own PostgreSQL, the backend Docker image, and the frontend on any Node host or Vercel.

Everything is configured with environment variables; the full list with defaults is in the [README](../README.md#configuration).
Migrations run automatically every time the backend container starts (`alembic upgrade head`).

> What was verified: `deploy.sh` was syntax-checked and dry-run with stubbed network tools (the secrets it pushes, the Vercel
> calls and token masking were checked); the backend was started and exercised against a fresh PostgreSQL with the documented
> commands. **Not verified in this pass:** a real Supabase project, a real Hugging Face Space build, a real Vercel deploy, and
> `docker build` of the backend image.

## A. Supabase + Hugging Face Space + Vercel

### 1. Supabase (database and file storage)

1. Create a project. Save the database password; it is shown once.
2. Storage: create a bucket named `files` with **public turned off**.
3. Database URL: *Settings → Database → Connection string → Session pooler* (port **5432**). Do not use the transaction pooler (6543):
   migrations run DDL and need session mode. If the generated password contains `%`, reset it to one without; Alembic's
   config parser treats `%` as interpolation and crashes on start. (`deploy.sh` refuses both mistakes.)
4. `SUPABASE_URL` is the project URL; the **service_role** key (*Settings → API*) is a server secret that can read and write
   every file in the bucket. Never put it in the frontend.
5. The `vector` extension is enabled by a migration (`CREATE EXTENSION`); no manual step is needed on Supabase.

Use `STORAGE_PROVIDER=supabase` and `USE_PGVECTOR=true` here: a Hugging Face Space's disk is **ephemeral**, so local storage and
ChromaDB would be lost on every restart.

### 2. Backend on a Hugging Face Space

1. Create a Space with SDK **Docker** (public or private; the free CPU tier works).
2. Push the contents of `backend/` (not the whole repo) to the Space repository. `backend/README.md` must stay: its YAML front matter
   (`sdk: docker`, `app_port: 7860`) is what tells Spaces how to build and serve it.
3. The first build takes 10–15 minutes (PyTorch and transformers wheels; the image uses the CPU-only torch build on Linux).
4. Set these in *Space → Settings → Variables and secrets*:

| Name | Value |
|---|---|
| `DATABASE_URL` | Supabase session-pooler URL (port 5432) |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_BUCKET` | from step 1 (`files`) |
| `STORAGE_PROVIDER` | `supabase` |
| `USE_PGVECTOR` | `true` |
| `SECRET_KEY`, `REFRESH_SECRET_KEY` | two different values from `openssl rand -hex 32` |
| `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_DAYS`, `REFRESH_TOKEN_EXPIRE_DAYS` | `HS256`, `30`, `45` (code defaults are 1 and 30) |
| `ENVIRONMENT` | `production` |
| `PLATFORM_ADMIN_EMAIL`, `PLATFORM_ADMIN_PASSWORD` | the first platform admin (see below) |
| `ALLOW_INSTITUTION_SIGNUP` | `false` unless schools may register themselves |
| `GROQ_API_KEY`, `GEMINI_API_KEY` | AI keys (optional but recommended; at least one for AI features) |
| `LLM_CHAT_MODELS`, `LLM_GENERATION_MODELS`, `LLM_FAST_MODELS`, `LLM_VISION_MODELS` | optional overrides ([ai.md](ai.md)) |
| `ALLOWED_ORIGINS` | your frontend URL(s), comma-separated |

Open `https://<user>-<space>.hf.space/docs` to check the API is up.

### 3. Frontend on Vercel

1. Import the repository and set the **root directory** to `frontend`.
2. Set, on the Production and Development scopes: `NEXT_PUBLIC_API_URL` = the Space URL (`https://<user>-<space>.hf.space`), and
   optionally `NEXT_PUBLIC_SITE_URL` = the public frontend URL (used for link previews; without it previews point at `http://localhost:3000`).
   Both are baked into the bundle at build time, so **redeploy after changing them**. Skip the Preview scope: the Vercel CLI asks for a
   branch name there and hangs when scripted.

### 4. CORS

`ALLOWED_ORIGINS` on the backend must list every frontend origin (production URL, any preview URL, `http://localhost:3000` if you point a
local frontend at the deployed API), comma-separated. Wildcards do not work because the API uses credentials.

### 5. One command

`deploy.sh` at the repository root does steps 2 to 4: it creates the Space, pushes the secrets, pushes `backend/` (without `tests/`, local data or `.env`), links and
deploys the frontend to Vercel, collects the Vercel aliases into `ALLOWED_ORIGINS` and restarts the Space. It assumes the Supabase project and bucket exist and asks for every value:

```bash
./deploy.sh            # prompts for each value (secrets are read without echo)
./deploy.sh --keys     # no prompts; reads keys/backend.env, keys/frontend.env, keys/deploy.env (gitignored)
```

Values are read from `KEY=value` lines. The names are the variables above plus `HF_USER`, `HF_TOKEN`, `HF_SPACE_NAME`
(default `unilms-backend`) and `VERCEL_PROJECT` (default `unilms`). Blank signing keys are generated (note: new keys sign everyone out).
In production mode it refuses to continue without `PLATFORM_ADMIN_EMAIL` and `PLATFORM_ADMIN_PASSWORD`. It never prints secrets; the Hugging Face
token is masked in any git output. It needs `git`, `curl`, `python3`, `openssl`, Node/npm, and a logged-in Vercel CLI.

### Free-tier behaviour to expect

- A free Space sleeps when idle and takes time to wake; the first request after a sleep is slow.
- A free Supabase project can pause after a period of inactivity. If it paused, wake it first, then restart the Space: the backend does not recover on its own once its database connection has died.
- Groq and Google AI Studio free tiers rate-limit; see [ai.md](ai.md) for measured numbers and what the app does about it.
- The backend runs one process; keep it that way (WebSocket rooms and rate limits are in memory).

## B. Self-hosted (Docker)

You need PostgreSQL (tested on 16) with the `vector` extension (for example the `pgvector/pgvector:pg16` image), the backend image, and somewhere to run the frontend.

```bash
# backend image (CPU-only PyTorch on Linux)
docker build -t unilms-backend ./backend

docker run -d --name unilms-backend -p 7860:7860 \
  -e DATABASE_URL="postgresql://unilms:<password>@<db-host>:5432/unilms" \
  -e SECRET_KEY="$(openssl rand -hex 32)" -e REFRESH_SECRET_KEY="$(openssl rand -hex 32)" \
  -e ENVIRONMENT=production \
  -e PLATFORM_ADMIN_EMAIL="owner@your-domain.com" -e PLATFORM_ADMIN_PASSWORD="<long unique password>" \
  -e ALLOWED_ORIGINS="https://app.your-domain.com" \
  -e STORAGE_PROVIDER=local -e USE_PGVECTOR=true \
  -e GROQ_API_KEY=... -e GEMINI_API_KEY=... \
  -v unilms-data:/app/data \
  unilms-backend
```

Notes:
- The image listens on `$PORT` (default `7860`) and runs migrations before starting. With `STORAGE_PROVIDER=local`, files live in `/app/data` and (with `USE_PGVECTOR=false`) ChromaDB indexes
  in `/app/data/embeddings`: mount a volume there, otherwise uploads vanish when the container is replaced. Or use Supabase storage with any Postgres.
- Frontend: `cd frontend && NEXT_PUBLIC_API_URL=https://api.your-domain.com npm run build && npm start` (port 3000), behind your TLS terminator, or deploy it to Vercel.
- Put a reverse proxy in front that terminates TLS and **overwrites** `X-Forwarded-For`; the per-IP limits (login, signup, invites) use its first value.
- Run one backend replica.

## Bootstrap in production

There are **no default accounts** when `ENVIRONMENT=production`. Set `PLATFORM_ADMIN_EMAIL` and `PLATFORM_ADMIN_PASSWORD` and start the backend: the platform admin is created if
missing (idempotent; an existing regular account with that email is never promoted). Sign in at the frontend `/login`; you land on `/platform`. There:

1. create an institution (the dialog shows the first admin's temporary password once), or enable *Allow institution signup* in Platform settings so schools can register themselves
   (`ALLOW_INSTITUTION_SIGNUP` sets the starting value; the platform setting overrides it);
2. optionally set per-institution limits (members, daily AI calls, AI on/off) and enable add-ons (Handwriting verification).

Without the two variables and without an existing platform admin, the backend logs a warning and `/platform` is unreachable.

## Production checklist

- [ ] `ENVIRONMENT=production` (no default accounts, no SQLAdmin, no error details in responses, signup off by default).
- [ ] Strong, distinct `SECRET_KEY` and `REFRESH_SECRET_KEY`; a long unique platform admin password; change the password once after first sign-in.
- [ ] `ALLOWED_ORIGINS` lists exactly your frontend origins.
- [ ] `STORAGE_PROVIDER=supabase` (or a persistent volume) and `USE_PGVECTOR=true` on platforms with ephemeral disks.
- [ ] Rotate any key that has ever been pasted into a chat, ticket or screenshot (Groq, Google AI Studio, Supabase service role, Hugging Face token).
- [ ] Backups: take your own scheduled `pg_dump` and a copy of the file bucket; this repository does not configure backups.
- [ ] Decide on `ALLOW_INSTITUTION_SIGNUP`; if open, consider per-institution limits (`max_users`, `ai_daily_quota`) set by the platform admin.
- [ ] Keep the frontend free of third-party scripts: the access token is kept in `localStorage`.
- [ ] Remember free-tier limits: AI rate limits, Space sleep, Supabase pause.
- [ ] Confirm `GET /public/config` and `GET /docs` respond, a login works, and an AI call returns (or degrades with a clear message).

## Operations

- **Logs:** Space → Logs (container), or `docker logs`. The AI layer logs provider, model and latency, never keys or prompts.
- **Migrations:** automatic on boot; manually `cd backend && ./migrate.sh`. There is exactly one Alembic head; see [development.md](development.md).
- **Demo data in a non-production environment:** `uv run python -m app.seeders.demo` (refuses to run with `ENVIRONMENT=production` unless `--force`).
- **Deleting an institution** (platform console) removes its rows, files and vector indexes and cannot be undone; it must be suspended first and the slug retyped.
