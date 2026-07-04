# Deploy scripts — one-shot production deploy

`deploy.sh` / `deploy.ps1` / `deploy.bat` (repo root) reproduce the full production deployment from scratch: Supabase project → HF Space (backend) → Vercel (frontend).

> The scripts contain **no credentials** — they prompt for every key at runtime, so they are safe to keep in the repo. Credentials can be pre-seeded in the gitignored `keys/` folder (see below) or handed to teammates via the gitignored `share/` dumps. Both folders are in `.gitignore`; never commit real keys.

## Files

| File | Purpose |
|---|---|
| `deploy.sh` | Bash deploy — runs every step from DEPLOYMENT.md against a Supabase project + a fresh HF Space + a Vercel project. Prompts for every credential. |
| `deploy.ps1` | PowerShell equivalent. Identical flow. |
| `deploy.bat` | Windows shim — double-click runs `deploy.ps1` with `-ExecutionPolicy Bypass`. |

Two gitignored credential locations:

- **`keys/`** — machine-readable env files the scripts auto-load as prompt defaults: `keys/backend.env`, `keys/frontend.env`, `keys/deploy.env` (HF_USER/HF_TOKEN/VERCEL_PROJECT etc.). With these present you can run fully non-interactive: `./deploy.sh --keys` (PowerShell: `-Keys`).
- **`share/`** — human-readable dumps of the live deployment (`secrets.txt`, `backend.env`, `frontend.env`) for handing to teammates privately.

## Prereqs on the box running `deploy.*`

- `git`, `curl`, `python` (any 3.x), `openssl` (POSIX path)
- Node + npm; `vercel login` once (the scripts fall back to `npx -y vercel@latest` if the CLI isn't installed globally)
- Supabase project already exists — full session-pooler `DATABASE_URL`, project URL, and service_role JWT in hand — **with the storage bucket already created** (public OFF, default name `files`; the scripts do not create it — use the dashboard or the curl in the swap section below)
- An HF write token (`hf_…`) for an account that can own the Space

## What the script does (in order)

1. Auto-loads `keys/*.env` as defaults, then prompts for each value (HF user/token, full `DATABASE_URL`, Supabase URL/service-key/bucket, Groq, Gemini, Vercel project name) — Enter accepts the saved default; `--keys` / `-Keys` skips prompting entirely.
2. Generates fresh `SECRET_KEY` + `REFRESH_SECRET_KEY` (32-byte hex).
3. Creates the HF Space (`POST /api/repos/create`, `sdk: docker, private: false`). 409 on re-run is ignored.
4. Pushes the backend env as Space **secrets** (Settings → Variables and secrets) via `POST /api/spaces/<user>/<space>/secrets`.
5. Clones the empty Space repo to a temp dir, copies `backend/` over (excluding `.venv`, `__pycache__`, `data/`, `chroma_db/`, `*.pyc`, `.env`), commits, pushes — HF starts the Docker build automatically.
6. Resets `frontend/.vercel/`, links the Vercel project, sets `NEXT_PUBLIC_API_URL` for production + development scopes, runs `vercel deploy --prod`.
7. Reads back all Vercel aliases, builds the comma-separated `ALLOWED_ORIGINS` list, pushes it as the final secret, restarts the Space.
8. Prints URLs + a one-liner to poll the build stage.

## Run it

```bash
# POSIX
chmod +x deploy.sh
./deploy.sh            # interactive (keys/ values offered as defaults)
./deploy.sh --keys     # non-interactive, uses keys/*.env verbatim
```

```powershell
# Windows
.\deploy.bat
# or:  powershell -ExecutionPolicy Bypass -File deploy.ps1        # add -Keys for non-interactive
```

First build of the HF Space takes ~10–15 min (torch + transformers wheels). Watch:

```
https://huggingface.co/spaces/<HF_USER>/<HF_SPACE_NAME>?logs=build    (then ?logs=container once running)
```

## Known landmines (script handles them)

- **`%` in DB password → alembic boot crash.** `configparser` interprets `%` as interpolation syntax (`ValueError: invalid interpolation syntax`). The script refuses passwords containing `%`. Use a password with `! @ # $ . _ -` instead — those parse fine. Never URL-encode the password in `DATABASE_URL`.
- **`vercel env add` and the preview scope.** The CLI prompts for a branch name for preview scope, which hangs in non-interactive mode. We only set production + development; preview is unused.
- **Re-running the script on an existing Space.** Create returns 409, push is a normal git push, secrets upsert. Safe to re-run.
- **Old `.vercel/` link.** Wiped before `vercel link` so the script can move between Vercel projects cleanly.

## Swapping to a different Supabase project (no full redeploy)

Only three Space secrets change — update them and restart; the boot-time `alembic upgrade head` builds the schema in the new DB:

```bash
for KV in \
  'DATABASE_URL=postgresql://postgres.<REF>:<RAW_PASSWORD>@aws-X-<REGION>.pooler.supabase.com:5432/postgres' \
  'SUPABASE_URL=https://<REF>.supabase.co' \
  'SUPABASE_SERVICE_KEY=<service_role JWT>'; do
  KEY="${KV%%=*}"; VALUE="${KV#*=}"
  curl -s -X POST "https://huggingface.co/api/spaces/<USER>/<SPACE>/secrets" \
    -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
    -d "{\"key\":\"$KEY\",\"value\":\"$VALUE\"}"
done
# create the bucket on the new project (public OFF)
curl -s -X POST "https://<REF>.supabase.co/storage/v1/bucket" \
  -H "Authorization: Bearer <service_role JWT>" -H "Content-Type: application/json" \
  -d '{"id":"files","name":"files","public":false}'
# restart to apply
curl -s -X POST "https://huggingface.co/api/spaces/<USER>/<SPACE>/restart" \
  -H "Authorization: Bearer $HF_TOKEN"
```

## Manual fallback

If the script fails partway through, see `DEPLOYMENT.md §6` at the repo root — it has the same steps as raw curl/git commands you can run by hand.

## Rotating the throwaway keys

When you're done with the showcase:

1. Supabase → Project → Settings → Database → Reset password → also rotate the service_role JWT under Settings → API → "Reset JWT Secret".
2. HF → Settings → Access Tokens → revoke the write token used for the deploy.
3. Groq Console → Keys → revoke.
4. Google AI Studio → revoke the Gemini key.
5. Delete any local `share/` and `keys/` credential files.
