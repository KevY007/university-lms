# share/ — internal team deploy kit

Throwaway-key credentials + a one-shot deploy script that reproduces production from scratch.

> **Do not push this folder to a public repo.** It is gitignored at the repo root. Hand it to teammates over a private channel.

## Files

| File | Purpose |
|---|---|
| `deploy.sh` | Bash deploy — runs every step from DEPLOYMENT.md against a Supabase project + a fresh HF Space + a Vercel project. Prompts for every credential. |
| `deploy.ps1` | PowerShell equivalent. Identical flow. |
| `deploy.bat` | Windows shim — double-click runs `deploy.ps1` with `-ExecutionPolicy Bypass`. |
| `secrets.txt` | Human-readable dump of every URL, key, and password currently wired into the live deploy. |
| `backend.env` | Drop-in `backend/.env` for running locally against the live Supabase project. |
| `frontend.env` | Drop-in `frontend/.env` for running the frontend against the live HF backend. |

## Prereqs on the box running `deploy.*`

- `git`, `curl`, `python` (any 3.x), `openssl` (POSIX path)
- Node + `npm i -g vercel`, then `vercel login` once
- Supabase project already exists (project ref + DB password + service_role JWT in hand) **with a storage bucket created (public OFF)**
- An HF write token (`hf_…`) for an account that can own the Space

## What the script does (in order)

1. Prompts for credentials (HF user/token, Supabase ref/region/password/service-key/bucket, Groq, Gemini, Vercel project name).
2. Generates fresh `SECRET_KEY` + `REFRESH_SECRET_KEY` (32-byte hex).
3. Creates the HF Space (`POST /api/repos/create`, `sdk: docker, private: false`). 409 on re-run is ignored.
4. Pushes 15 secrets to the Space.
5. Clones the empty Space repo to a temp dir, copies `backend/` over (excluding `.venv`, `__pycache__`, `data/`, `chroma_db/`, `*.pyc`, `.env`), commits, pushes — HF starts the Docker build automatically.
6. Resets `frontend/.vercel/`, links the Vercel project, sets `NEXT_PUBLIC_API_URL` for production + development scopes, runs `vercel deploy --prod`.
7. Reads back all Vercel aliases, builds the comma-separated `ALLOWED_ORIGINS` list, pushes it as the 16th secret, restarts the Space.
8. Prints URLs + a one-liner to poll the build stage.

## Run it

```bash
# POSIX
chmod +x share/deploy.sh
bash share/deploy.sh
```

```powershell
# Windows
.\share\deploy.bat
# or:  powershell -ExecutionPolicy Bypass -File share\deploy.ps1
```

First build of the HF Space takes ~10–15 min (torch + transformers wheels). Watch:

```
https://huggingface.co/spaces/<HF_USER>/<HF_SPACE_NAME>?logs=container
```

## Known landmines (script handles them)

- **`%` in DB password → alembic boot crash.** `configparser` interprets `%` as interpolation syntax (`ValueError: invalid interpolation syntax`). The script refuses passwords containing `%`. Use a password with `! @ # $ . _ -` instead — those parse fine.
- **`vercel env add` and the preview scope.** The CLI prompts for a branch name for preview scope, which hangs in non-interactive mode. We only set production + development; preview is unused.
- **Re-running the script on an existing Space.** Create returns 409, push is a normal git push, secrets upsert. Safe to re-run.
- **Old `.vercel/` link.** Wiped before `vercel link` so the script can move between Vercel projects cleanly.

## Manual fallback

If the script fails partway through, see `DEPLOYMENT.md §6` at the repo root — it has the same steps as raw curl/git commands you can run by hand.

## Rotating these throwaway keys

When you're done with the showcase:

1. Supabase → Project → Settings → Database → Reset password → also rotate the service_role JWT under Settings → API → "Reset JWT Secret".
2. HF → Settings → Access Tokens → revoke `***REMOVED-HF_TOKEN***`.
3. Groq Console → Keys → revoke.
4. Google AI Studio → revoke the Gemini key.
5. Delete this folder.
