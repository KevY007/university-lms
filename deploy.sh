#!/usr/bin/env bash
# University LMS full deploy: Supabase + Hugging Face Space + Vercel
# Automates the steps in deploy.md. Re-runnable.
#
# Default: prompts for every credential live. Press Enter to accept the value
# shown in [brackets] (auto-loaded from keys/*.env when those files exist).
#
# Flags:
#   --keys          Skip all prompts; use keys/*.env values verbatim.
#
# Prereqs:
#   - git, curl, python3, openssl
#   - Node + npm (Vercel CLI runs via `npx -y vercel@latest` if not installed)
#   - `vercel login` already done once on this machine (script will prompt if not)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
KEYS_DIR="${REPO_ROOT}/keys"
NO_PROMPT=0
[ "${1:-}" = "--keys" ] && NO_PROMPT=1

# ── helpers ────────────────────────────────────────────────────────────────
load_env_file() {
  local file=$1
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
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

prompt() {
  # $1 var name, $2 message, $3 default (optional)
  local var=$1 msg=$2 default=${3:-} val
  if [ "$NO_PROMPT" -eq 1 ]; then
    if [ -z "$default" ]; then echo "ERROR: --keys mode but $var has no value"; exit 1; fi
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

prompt_secret() {
  # $1 var, $2 message, $3 default (shown masked as "*****" when present)
  local var=$1 msg=$2 default=${3:-} val
  if [ "$NO_PROMPT" -eq 1 ]; then
    if [ -z "$default" ]; then echo "ERROR: --keys mode but $var has no value"; exit 1; fi
    printf -v "$var" '%s' "$default"
    return
  fi
  if [ -n "$default" ]; then
    read -srp "  $msg [press Enter to use saved value]: " val; echo
    val=${val:-$default}
  else
    read -srp "  $msg: " val; echo
  fi
  printf -v "$var" '%s' "$val"
}

# ── auto-load defaults from keys/ (silently — used as prompt defaults) ─────
load_env_file "${KEYS_DIR}/backend.env"
load_env_file "${KEYS_DIR}/frontend.env"
load_env_file "${KEYS_DIR}/deploy.env"

# Save loaded values as defaults BEFORE prompting overwrites them.
D_HF_USER="${HF_USER:-}"
D_HF_TOKEN="${HF_TOKEN:-}"
D_HF_SPACE_NAME="${HF_SPACE_NAME:-university-lms-backend}"
D_VERCEL_PROJECT="${VERCEL_PROJECT:-university-lms}"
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
D_ENVIRONMENT="${ENVIRONMENT:-production}"
D_ALLOWED_ORIGINS="${ALLOWED_ORIGINS:-http://localhost:3000}"
D_NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-}"

echo "=========================================="
echo " University LMS deploy - Supabase + HF + Vercel"
echo "=========================================="
if [ "$NO_PROMPT" -eq 1 ]; then
  echo "  --keys mode: using ${KEYS_DIR}/*.env without prompts"
else
  echo "  Prompts shown below. Press Enter to accept [bracketed defaults]."
  echo "  Defaults are auto-loaded from ${KEYS_DIR}/*.env when present."
fi
echo

echo "[Hugging Face]"
prompt        HF_USER       "HF username"                 "$D_HF_USER"
prompt        HF_SPACE_NAME "HF Space name"               "$D_HF_SPACE_NAME"
prompt_secret HF_TOKEN      "HF write token (hf_...)"     "$D_HF_TOKEN"

echo
echo "[Supabase]"
prompt_secret DATABASE_URL         "DATABASE_URL (postgresql://...pooler.supabase.com:5432/postgres)" "$D_DATABASE_URL"
prompt        SUPABASE_URL         "SUPABASE_URL (https://<ref>.supabase.co)"                          "$D_SUPABASE_URL"
prompt_secret SUPABASE_SERVICE_KEY "Supabase service_role JWT"                                         "$D_SUPABASE_SERVICE_KEY"
prompt        SUPABASE_BUCKET      "Storage bucket name"                                               "$D_SUPABASE_BUCKET"

case "$DATABASE_URL" in *"%"*)
  echo "ERROR: DATABASE_URL contains '%' - alembic configparser will reject it."
  exit 1 ;;
esac

echo
echo "[Runtime / JWT]"
prompt_secret SECRET_KEY                "JWT SECRET_KEY (32-byte hex)"          "$D_SECRET_KEY"
prompt_secret REFRESH_SECRET_KEY        "JWT REFRESH_SECRET_KEY (32-byte hex)"  "$D_REFRESH_SECRET_KEY"
prompt        ALGORITHM                 "JWT algorithm"                          "$D_ALGORITHM"
prompt        ACCESS_TOKEN_EXPIRE_DAYS  "ACCESS_TOKEN_EXPIRE_DAYS"               "$D_ACCESS_TOKEN_EXPIRE_DAYS"
prompt        REFRESH_TOKEN_EXPIRE_DAYS "REFRESH_TOKEN_EXPIRE_DAYS"              "$D_REFRESH_TOKEN_EXPIRE_DAYS"
prompt        STORAGE_PROVIDER          "STORAGE_PROVIDER"                       "$D_STORAGE_PROVIDER"
prompt        USE_PGVECTOR              "USE_PGVECTOR"                           "$D_USE_PGVECTOR"
prompt        ENVIRONMENT               "ENVIRONMENT"                            "$D_ENVIRONMENT"

# If user left SECRET_KEY blank entirely, mint fresh ones.
if [ -z "${SECRET_KEY:-}" ];        then SECRET_KEY=$(openssl rand -hex 32);        echo "  (generated fresh SECRET_KEY)"; fi
if [ -z "${REFRESH_SECRET_KEY:-}" ]; then REFRESH_SECRET_KEY=$(openssl rand -hex 32); echo "  (generated fresh REFRESH_SECRET_KEY)"; fi

echo
echo "[LLM providers]"
prompt_secret GROQ_API_KEY   "Groq API key (gsk_...)"             "$D_GROQ_API_KEY"
prompt_secret GEMINI_API_KEY "Gemini API key (AIza... or AQ...)"  "$D_GEMINI_API_KEY"

echo
echo "[Frontend / Vercel]"
prompt VERCEL_PROJECT      "Vercel project name"                "$D_VERCEL_PROJECT"
prompt NEXT_PUBLIC_API_URL "Backend URL for frontend (NEXT_PUBLIC_API_URL)" "${D_NEXT_PUBLIC_API_URL:-https://${HF_USER}-${HF_SPACE_NAME}.hf.space}"

# ALLOWED_ORIGINS is rebuilt post-deploy from Vercel aliases, but seed an initial value.
ALLOWED_ORIGINS="$D_ALLOWED_ORIGINS"

API_URL="$NEXT_PUBLIC_API_URL"

# ── vercel CLI: use global if present, else npx (no install required) ──────
if command -v vercel >/dev/null 2>&1; then
  echo
  echo "  vercel CLI found on PATH"
  vercel_cmd() { vercel "$@"; }
else
  echo
  echo "  vercel CLI not on PATH - using 'npx -y vercel@latest' (no install needed)"
  vercel_cmd() { npx -y vercel@latest "$@"; }
fi

# Ensure user is logged in (cheap probe)
if ! vercel_cmd whoami >/dev/null 2>&1; then
  echo "  Not logged into Vercel. Launching 'vercel login'..."
  vercel_cmd login
fi

# ── HF helpers ─────────────────────────────────────────────────────────────
hf_create_space() {
  curl -s -X POST https://huggingface.co/api/repos/create \
    -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
    -d "{\"name\":\"${HF_SPACE_NAME}\",\"organization\":\"${HF_USER}\",\"type\":\"space\",\"sdk\":\"docker\",\"private\":false}" \
    | head -c 200; echo
}
hf_push_secret() {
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
echo "==> 1/6  Create HF Space ${HF_USER}/${HF_SPACE_NAME}"
hf_create_space || true

echo "==> 2/6  Push HF Space secrets"
hf_push_secret "DATABASE_URL"             "$DATABASE_URL"
hf_push_secret "SUPABASE_URL"             "$SUPABASE_URL"
hf_push_secret "SUPABASE_SERVICE_KEY"     "$SUPABASE_SERVICE_KEY"
hf_push_secret "SUPABASE_BUCKET"          "$SUPABASE_BUCKET"
hf_push_secret "STORAGE_PROVIDER"         "$STORAGE_PROVIDER"
hf_push_secret "USE_PGVECTOR"             "$USE_PGVECTOR"
hf_push_secret "SECRET_KEY"               "$SECRET_KEY"
hf_push_secret "REFRESH_SECRET_KEY"       "$REFRESH_SECRET_KEY"
hf_push_secret "ALGORITHM"                "$ALGORITHM"
hf_push_secret "ACCESS_TOKEN_EXPIRE_DAYS" "$ACCESS_TOKEN_EXPIRE_DAYS"
hf_push_secret "REFRESH_TOKEN_EXPIRE_DAYS" "$REFRESH_TOKEN_EXPIRE_DAYS"
hf_push_secret "GROQ_API_KEY"             "$GROQ_API_KEY"
hf_push_secret "GEMINI_API_KEY"           "$GEMINI_API_KEY"
hf_push_secret "ENVIRONMENT"              "$ENVIRONMENT"
hf_push_secret "ALLOWED_ORIGINS"          "$ALLOWED_ORIGINS"

echo "==> 3/6  Push backend code to HF Space"
SPACE_DIR="$(mktemp -d)/university-lms-space"
git clone "https://${HF_USER}:${HF_TOKEN}@huggingface.co/spaces/${HF_USER}/${HF_SPACE_NAME}" "$SPACE_DIR" 2>&1 | tail -3
cd "${REPO_ROOT}/backend"
find . \
  -path './.venv' -prune -o \
  -path './__pycache__' -prune -o \
  -path './data' -prune -o \
  -path './chroma_db' -prune -o \
  -path './.pytest_cache' -prune -o \
  -path './htmlcov' -prune -o \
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
git config user.email "deploy@university-lms"
git config user.name  "deploy"
git add -A
git commit -m "deploy" >/dev/null 2>&1 || echo "  (no changes to commit)"
git push origin main 2>&1 | tail -3

echo "==> 4/6  Vercel frontend deploy (project: ${VERCEL_PROJECT})"
cd "${REPO_ROOT}/frontend"
rm -rf .vercel
vercel_cmd link --yes --project "${VERCEL_PROJECT}" 2>&1 | tail -3

# Set NEXT_PUBLIC_API_URL on production + development (rm+add for idempotency).
# Use --value flag to avoid stdin pipe / quote-stripping bugs.
for scope in production development; do
  vercel_cmd env rm NEXT_PUBLIC_API_URL "$scope" --yes >/dev/null 2>&1 || true
  vercel_cmd env add NEXT_PUBLIC_API_URL "$scope" --value "$API_URL" --no-sensitive --yes >/dev/null
done

DEPLOY_OUT=$(vercel_cmd deploy --prod --yes --force 2>&1)
DEPLOY_URL=$(echo "$DEPLOY_OUT" | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | tail -1)
echo "  Frontend deployment URL: $DEPLOY_URL"

echo "==> 5/6  Collect Vercel aliases and wire CORS"
ALIASES=$(vercel_cmd alias ls 2>&1 | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | sort -u)
ORIGINS="http://localhost:3000"
for a in $ALIASES; do ORIGINS="${ORIGINS},${a}"; done
[ -n "$DEPLOY_URL" ] && ORIGINS="${ORIGINS},${DEPLOY_URL}"
hf_push_secret "ALLOWED_ORIGINS" "$ORIGINS"

echo "==> 6/6  Restart HF Space"
hf_restart

echo
echo "=========================================="
echo " DONE"
echo "=========================================="
echo "  Backend:        ${API_URL}"
echo "  Backend /docs:  ${API_URL}/docs"
echo "  Frontend:       ${DEPLOY_URL}"
echo "  HF logs:        https://huggingface.co/spaces/${HF_USER}/${HF_SPACE_NAME}?logs=container"
echo "  Vercel project: https://vercel.com/dashboard"
echo
echo "First build takes 10-15 min (torch + transformers wheels)."
