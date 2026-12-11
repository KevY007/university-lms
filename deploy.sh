#!/usr/bin/env bash
# UniLMS deploy: backend on a Hugging Face Space (Docker), frontend on Vercel, database and
# file storage on an existing Supabase project. Re-runnable. See docs/deployment.md.
#
# What it does:
#   1. creates the Space (if missing)
#   2. pushes the backend's environment to the Space as secrets
#   3. pushes backend/ to the Space repo (the Docker build starts; migrations run on boot)
#   4. links and deploys frontend/ to Vercel with NEXT_PUBLIC_API_URL (and optionally NEXT_PUBLIC_SITE_URL)
#   5. sets ALLOWED_ORIGINS on the Space from the Vercel aliases
#   6. restarts the Space
#
# It does NOT create the Supabase project or bucket: do that first (docs/deployment.md, section 1).
#
# Default: prompts for every value. Press Enter to accept the value in [brackets] (auto-loaded from
# keys/*.env when those gitignored files exist). Secrets are read without echo and never printed.
#
# Flags:
#   --keys          Skip all prompts; use keys/*.env values verbatim (required values must be present).
#
# Prereqs:
#   - git, curl, python3, openssl
#   - Node + npm (the Vercel CLI runs via `npx -y vercel@latest` if it is not installed)
#   - `vercel login` already done on this machine (the script starts it if not)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
KEYS_DIR="${REPO_ROOT}/keys"
NO_PROMPT=0
[ "${1:-}" = "--keys" ] && NO_PROMPT=1

SPACE_TMP=""
cleanup() { [ -n "$SPACE_TMP" ] && rm -rf "$SPACE_TMP"; }
trap cleanup EXIT

# ── helpers ────────────────────────────────────────────────────────────────
load_env_file() {
  local file=$1
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      local k="${BASH_REMATCH[1]}" v="${BASH_REMATCH[2]}"
      if [[ "$v" =~ ^\"(.*)\"$ ]] || [[ "$v" =~ ^\'(.*)\'$ ]]; then
        v="${BASH_REMATCH[1]}"
      fi
      printf -v "$k" '%s' "$v"
      export "$k"
    fi
  done < "$file"
}

# prompt VAR "message" [default] [optional]
#   optional=1 allows an empty answer (and an empty value in --keys mode)
prompt() {
  local var=$1 msg=$2 default=${3:-} optional=${4:-0} val
  if [ "$NO_PROMPT" -eq 1 ]; then
    if [ -z "$default" ] && [ "$optional" != "1" ]; then echo "ERROR: --keys mode but $var has no value"; exit 1; fi
    printf -v "$var" '%s' "$default"
    return
  fi
  if [ -n "$default" ]; then
    read -rp "  $msg [$default]: " val
    val=${val:-$default}
  else
    read -rp "  $msg: " val
  fi
  printf -v "$var" '%s' "$val"
}

# prompt_secret VAR "message" [default] [optional]   (no echo; a saved default is never printed)
prompt_secret() {
  local var=$1 msg=$2 default=${3:-} optional=${4:-0} val
  if [ "$NO_PROMPT" -eq 1 ]; then
    if [ -z "$default" ] && [ "$optional" != "1" ]; then echo "ERROR: --keys mode but $var has no value"; exit 1; fi
    printf -v "$var" '%s' "$default"
    return
  fi
  if [ -n "$default" ]; then
    read -srp "  $msg [press Enter to use the saved value]: " val; echo
    val=${val:-$default}
  else
    read -srp "  $msg: " val; echo
  fi
  printf -v "$var" '%s' "$val"
}

# Replace the token in any text passing through (git sometimes echoes URLs on errors).
mask() { sed -e "s#${HF_TOKEN}#***#g"; }

# ── auto-load defaults from keys/ (silently; used as prompt defaults) ───────
load_env_file "${KEYS_DIR}/backend.env"
load_env_file "${KEYS_DIR}/frontend.env"
load_env_file "${KEYS_DIR}/deploy.env"

D_HF_USER="${HF_USER:-}"
D_HF_TOKEN="${HF_TOKEN:-}"
D_HF_SPACE_NAME="${HF_SPACE_NAME:-unilms-backend}"
D_VERCEL_PROJECT="${VERCEL_PROJECT:-unilms}"
D_DATABASE_URL="${DATABASE_URL:-}"
D_SUPABASE_URL="${SUPABASE_URL:-}"
D_SUPABASE_SERVICE_KEY="${SUPABASE_SERVICE_KEY:-}"
D_SUPABASE_BUCKET="${SUPABASE_BUCKET:-files}"
D_STORAGE_PROVIDER="${STORAGE_PROVIDER:-supabase}"
D_USE_PGVECTOR="${USE_PGVECTOR:-true}"
D_SECRET_KEY="${SECRET_KEY:-}"
D_REFRESH_SECRET_KEY="${REFRESH_SECRET_KEY:-}"
D_ALGORITHM="${ALGORITHM:-HS256}"
D_ACCESS_TOKEN_EXPIRE_DAYS="${ACCESS_TOKEN_EXPIRE_DAYS:-30}"
D_REFRESH_TOKEN_EXPIRE_DAYS="${REFRESH_TOKEN_EXPIRE_DAYS:-45}"
D_GROQ_API_KEY="${GROQ_API_KEY:-}"
D_GEMINI_API_KEY="${GEMINI_API_KEY:-}"
D_LLM_CHAT_MODELS="${LLM_CHAT_MODELS:-}"
D_LLM_GENERATION_MODELS="${LLM_GENERATION_MODELS:-}"
D_LLM_FAST_MODELS="${LLM_FAST_MODELS:-}"
D_LLM_VISION_MODELS="${LLM_VISION_MODELS:-}"
D_PLATFORM_ADMIN_EMAIL="${PLATFORM_ADMIN_EMAIL:-}"
D_PLATFORM_ADMIN_PASSWORD="${PLATFORM_ADMIN_PASSWORD:-}"
D_ALLOW_INSTITUTION_SIGNUP="${ALLOW_INSTITUTION_SIGNUP:-false}"
D_ENVIRONMENT="${ENVIRONMENT:-production}"
D_ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-http://localhost:3000}"
D_NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-}"
D_NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-}"

echo "=========================================="
echo " UniLMS deploy: Hugging Face Space + Vercel (Supabase must already exist)"
echo "=========================================="
if [ "$NO_PROMPT" -eq 1 ]; then
  echo "  --keys mode: using ${KEYS_DIR}/*.env without prompts"
else
  echo "  Press Enter to accept [bracketed defaults]. Saved values load from ${KEYS_DIR}/*.env when present."
fi
echo

echo "[Hugging Face]"
prompt        HF_USER       "HF username"             "$D_HF_USER"
prompt        HF_SPACE_NAME "HF Space name"           "$D_HF_SPACE_NAME"
prompt_secret HF_TOKEN      "HF write token (hf_...)" "$D_HF_TOKEN"

echo
echo "[Supabase]"
prompt_secret DATABASE_URL         "DATABASE_URL (session pooler, port 5432)" "$D_DATABASE_URL"
prompt        SUPABASE_URL         "SUPABASE_URL (https://<ref>.supabase.co)"  "$D_SUPABASE_URL"
prompt_secret SUPABASE_SERVICE_KEY "Supabase service_role key"                 "$D_SUPABASE_SERVICE_KEY"
prompt        SUPABASE_BUCKET      "Storage bucket name (private)"             "$D_SUPABASE_BUCKET"

case "$DATABASE_URL" in *"%"*)
  echo "ERROR: DATABASE_URL contains '%' - Alembic's config parser rejects it. Reset the database password to one without '%'."
  exit 1 ;;
esac
case "$DATABASE_URL" in *":6543/"*)
  echo "ERROR: DATABASE_URL uses port 6543 (transaction pooler). Use the session pooler on port 5432: migrations need session mode."
  exit 1 ;;
esac

echo
echo "[Runtime]"
prompt_secret SECRET_KEY                "JWT SECRET_KEY (blank = generate)"          "$D_SECRET_KEY" 1
prompt_secret REFRESH_SECRET_KEY        "JWT REFRESH_SECRET_KEY (blank = generate)"  "$D_REFRESH_SECRET_KEY" 1
prompt        ALGORITHM                 "JWT algorithm"                               "$D_ALGORITHM"
prompt        ACCESS_TOKEN_EXPIRE_DAYS  "ACCESS_TOKEN_EXPIRE_DAYS"                    "$D_ACCESS_TOKEN_EXPIRE_DAYS"
prompt        REFRESH_TOKEN_EXPIRE_DAYS "REFRESH_TOKEN_EXPIRE_DAYS"                   "$D_REFRESH_TOKEN_EXPIRE_DAYS"
prompt        STORAGE_PROVIDER          "STORAGE_PROVIDER (supabase|local)"            "$D_STORAGE_PROVIDER"
prompt        USE_PGVECTOR              "USE_PGVECTOR (true|false)"                    "$D_USE_PGVECTOR"
prompt        ENVIRONMENT               "ENVIRONMENT"                                  "$D_ENVIRONMENT"

# Blank signing keys are generated fresh. NOTE: a new key logs everyone out; keep the values in keys/ to reuse them.
if [ -z "${SECRET_KEY:-}" ];         then SECRET_KEY=$(openssl rand -hex 32);         echo "  (generated a new SECRET_KEY)"; fi
if [ -z "${REFRESH_SECRET_KEY:-}" ]; then REFRESH_SECRET_KEY=$(openssl rand -hex 32); echo "  (generated a new REFRESH_SECRET_KEY)"; fi

echo
echo "[Platform]"
prompt        PLATFORM_ADMIN_EMAIL      "Platform admin email (creates the first platform admin)" "$D_PLATFORM_ADMIN_EMAIL"
prompt_secret PLATFORM_ADMIN_PASSWORD   "Platform admin password (long and unique)"                 "$D_PLATFORM_ADMIN_PASSWORD"
prompt        ALLOW_INSTITUTION_SIGNUP  "Allow schools to sign themselves up? (true|false)"        "$D_ALLOW_INSTITUTION_SIGNUP"

echo
echo "[AI providers] (leave both blank to run without AI features)"
prompt_secret GROQ_API_KEY   "Groq API key (gsk_...)"            "$D_GROQ_API_KEY"   1
prompt_secret GEMINI_API_KEY "Google AI Studio (Gemini) API key" "$D_GEMINI_API_KEY" 1
echo "  Optional model chains (provider:model,provider:model). Blank keeps the built-in defaults."
prompt LLM_CHAT_MODELS       "LLM_CHAT_MODELS"       "$D_LLM_CHAT_MODELS"       1
prompt LLM_GENERATION_MODELS "LLM_GENERATION_MODELS" "$D_LLM_GENERATION_MODELS" 1
prompt LLM_FAST_MODELS       "LLM_FAST_MODELS"       "$D_LLM_FAST_MODELS"       1
prompt LLM_VISION_MODELS     "LLM_VISION_MODELS"     "$D_LLM_VISION_MODELS"     1

echo
echo "[Frontend / Vercel]"
prompt VERCEL_PROJECT         "Vercel project name"                                 "$D_VERCEL_PROJECT"
prompt NEXT_PUBLIC_API_URL    "Backend URL for the frontend (NEXT_PUBLIC_API_URL)"  "${D_NEXT_PUBLIC_API_URL:-https://${HF_USER}-${HF_SPACE_NAME}.hf.space}"
prompt NEXT_PUBLIC_SITE_URL   "Public frontend URL for link previews (optional)"    "$D_NEXT_PUBLIC_SITE_URL" 1

# ALLOWED_ORIGINS is rebuilt after the Vercel deploy from the project's aliases; seed an initial value.
ALLOWED_ORIGINS="$D_ALLOWED_ORIGINS"
API_URL="$NEXT_PUBLIC_API_URL"

if [ "$ENVIRONMENT" = "production" ] && { [ -z "$PLATFORM_ADMIN_EMAIL" ] || [ -z "$PLATFORM_ADMIN_PASSWORD" ]; }; then
  echo "ERROR: ENVIRONMENT=production needs PLATFORM_ADMIN_EMAIL and PLATFORM_ADMIN_PASSWORD (there are no default accounts in production)."
  exit 1
fi
if [ -z "${GROQ_API_KEY:-}" ] && [ -z "${GEMINI_API_KEY:-}" ]; then
  echo "  WARNING: no AI key given. The app runs, but tutor, generation and practice quizzes will answer 503."
fi

# ── vercel CLI: use global if present, else npx (no install required) ──────
if command -v vercel >/dev/null 2>&1; then
  echo
  echo "  vercel CLI found on PATH"
  vercel_cmd() { vercel "$@"; }
else
  echo
  echo "  vercel CLI not on PATH - using 'npx -y vercel@latest'"
  vercel_cmd() { npx -y vercel@latest "$@"; }
fi

if ! vercel_cmd whoami >/dev/null 2>&1; then
  echo "  Not logged into Vercel. Launching 'vercel login'..."
  vercel_cmd login
fi

# ── Hugging Face helpers ───────────────────────────────────────────────────
hf_create_space() {
  curl -s -X POST https://huggingface.co/api/repos/create \
    -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
    -d "{\"name\":\"${HF_SPACE_NAME}\",\"organization\":\"${HF_USER}\",\"type\":\"space\",\"sdk\":\"docker\",\"private\":false}" \
    | head -c 200 | mask; echo
}
hf_push_secret() {
  # $1 key, $2 value. An empty value is skipped (keeps the built-in default).
  [ -n "$2" ] || return 0
  python3 -c "import json,sys; print(json.dumps({'key':sys.argv[1],'value':sys.argv[2]}))" "$1" "$2" \
    | curl -s -X POST "https://huggingface.co/api/spaces/${HF_USER}/${HF_SPACE_NAME}/secrets" \
        -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
        --data-binary @- > /dev/null
}
hf_restart() {
  curl -s -X POST "https://huggingface.co/api/spaces/${HF_USER}/${HF_SPACE_NAME}/restart" \
    -H "Authorization: Bearer $HF_TOKEN" > /dev/null
}

echo
echo "==> 1/6  Create HF Space ${HF_USER}/${HF_SPACE_NAME} (ignored if it already exists)"
hf_create_space || true

echo "==> 2/6  Push Space secrets"
for pair in \
  DATABASE_URL SUPABASE_URL SUPABASE_SERVICE_KEY SUPABASE_BUCKET STORAGE_PROVIDER USE_PGVECTOR \
  SECRET_KEY REFRESH_SECRET_KEY ALGORITHM ACCESS_TOKEN_EXPIRE_DAYS REFRESH_TOKEN_EXPIRE_DAYS \
  GROQ_API_KEY GEMINI_API_KEY LLM_CHAT_MODELS LLM_GENERATION_MODELS LLM_FAST_MODELS LLM_VISION_MODELS \
  PLATFORM_ADMIN_EMAIL PLATFORM_ADMIN_PASSWORD ALLOW_INSTITUTION_SIGNUP ENVIRONMENT ALLOWED_ORIGINS
do
  hf_push_secret "$pair" "${!pair:-}"
done

echo "==> 3/6  Push backend code to the Space"
SPACE_TMP="$(mktemp -d)"
SPACE_DIR="${SPACE_TMP}/unilms-space"
git clone "https://${HF_USER}:${HF_TOKEN}@huggingface.co/spaces/${HF_USER}/${HF_SPACE_NAME}" "$SPACE_DIR" 2>&1 | mask | tail -3
cd "${REPO_ROOT}/backend"
# Copy backend/ without local state or secrets. backend/README.md must be included: its front matter tells Spaces to use Docker on port 7860.
find . \
  -path './.venv' -prune -o \
  -path './__pycache__' -prune -o \
  -path './data' -prune -o \
  -path './chroma_db' -prune -o \
  -path './.pytest_cache' -prune -o \
  -path './htmlcov' -prune -o \
  -path './tests' -prune -o \
  -name '*.pyc' -prune -o \
  -name '.env' -prune -o \
  -name '.coverage' -prune -o \
  -name 'coverage.xml' -prune -o \
  -type f -print | while read -r f; do
    rel="${f#./}"
    mkdir -p "$SPACE_DIR/$(dirname "$rel")"
    cp "$f" "$SPACE_DIR/$rel"
  done
cd "$SPACE_DIR"
git config user.email "deploy@unilms"
git config user.name  "deploy"
git add -A
git commit -m "deploy" >/dev/null 2>&1 || echo "  (no changes to commit)"
git push origin main 2>&1 | mask | tail -3

echo "==> 4/6  Vercel frontend deploy (project: ${VERCEL_PROJECT})"
cd "${REPO_ROOT}/frontend"
rm -rf .vercel
vercel_cmd link --yes --project "${VERCEL_PROJECT}" 2>&1 | tail -3

# NEXT_PUBLIC_* values are baked in at build time. The Preview scope is skipped on purpose:
# the CLI prompts for a branch there and hangs when scripted.
set_vercel_env() {   # $1 name, $2 value
  [ -n "$2" ] || return 0
  for scope in production development; do
    vercel_cmd env rm "$1" "$scope" --yes >/dev/null 2>&1 || true
    vercel_cmd env add "$1" "$scope" --value "$2" --no-sensitive --yes >/dev/null
  done
}
set_vercel_env NEXT_PUBLIC_API_URL  "$API_URL"
set_vercel_env NEXT_PUBLIC_SITE_URL "$NEXT_PUBLIC_SITE_URL"

DEPLOY_OUT=$(vercel_cmd deploy --prod --yes --force 2>&1)
DEPLOY_URL=$(echo "$DEPLOY_OUT" | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | tail -1)
echo "  Frontend deployment URL: ${DEPLOY_URL:-unknown}"

echo "==> 5/6  Collect Vercel aliases and set CORS on the Space"
ALIASES=$(vercel_cmd alias ls 2>&1 | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | sort -u || true)
ORIGINS="http://localhost:3000"
for a in $ALIASES; do ORIGINS="${ORIGINS},${a}"; done
[ -n "$DEPLOY_URL" ] && ORIGINS="${ORIGINS},${DEPLOY_URL}"
[ -n "$NEXT_PUBLIC_SITE_URL" ] && ORIGINS="${ORIGINS},${NEXT_PUBLIC_SITE_URL}"
hf_push_secret "ALLOWED_ORIGINS" "$ORIGINS"

echo "==> 6/6  Restart the Space"
hf_restart

echo
echo "=========================================="
echo " DONE"
echo "=========================================="
echo "  Backend:        ${API_URL}"
echo "  API docs:       ${API_URL}/docs"
echo "  Frontend:       ${DEPLOY_URL:-see the Vercel dashboard}"
echo "  Space logs:     https://huggingface.co/spaces/${HF_USER}/${HF_SPACE_NAME}?logs=container"
echo
echo "The first Docker build takes 10-15 minutes (torch and transformers wheels). When the Space shows Running:"
echo "  1. open the frontend /login and sign in as ${PLATFORM_ADMIN_EMAIL:-the platform admin}; you land on /platform"
echo "  2. create the first institution (or turn on signup in Platform settings)"
