#!/usr/bin/env bash
# UniWise full deploy: Supabase + Hugging Face Space + Vercel
# Mirrors DEPLOYMENT.md exactly. Re-runnable.
#
# Usage:
#   bash share/deploy.sh
#
# Prereqs on the box running this:
#   - git, curl, python3, openssl
#   - vercel CLI installed and logged in (`vercel login`)
#
# This script prompts for every credential at runtime. Nothing is hard-coded.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# ── prompt helpers ──────────────────────────────────────────────────────────
prompt() {
  local var=$1 msg=$2 default=${3:-}
  local val
  if [ -n "$default" ]; then
    read -rp "  $msg [$default]: " val
    val=${val:-$default}
  else
    read -rp "  $msg: " val
  fi
  printf -v "$var" '%s' "$val"
}

prompt_secret() {
  local var=$1 msg=$2 val
  read -srp "  $msg: " val
  echo
  printf -v "$var" '%s' "$val"
}

echo "=========================================="
echo " UniWise deploy — Supabase + HF + Vercel"
echo "=========================================="
echo

echo "[Hugging Face]"
prompt HF_USER "HF username"
prompt HF_SPACE_NAME "HF Space name" "uniwise-backend"
prompt_secret HF_TOKEN "HF write token (hf_...)"

echo
echo "[Supabase]"
prompt SB_PROJECT_REF "Project ref (e.g. mkaapksizwebhzckwyho)"
prompt SB_REGION "Pooler region (e.g. eu-west-3, ap-south-1, eu-central-1)"
prompt SB_POOL_AWS "Pooler aws prefix" "aws-0"
prompt_secret SB_DB_PASS "Database password (raw — no URL encoding)"
prompt_secret SB_SERVICE_KEY "service_role JWT"
prompt SB_BUCKET "Storage bucket name (already created, public OFF)" "files"

# Refuse % in password — alembic configparser interprets it as interpolation.
if [[ "$SB_DB_PASS" == *"%"* ]]; then
  echo "ERROR: password contains '%' — alembic configparser will reject it."
  echo "Reset the password in Supabase to one without '%' and retry."
  exit 1
fi

echo
echo "[LLM providers]"
prompt_secret GROQ_KEY "Groq API key (gsk_...)"
prompt_secret GEMINI_KEY "Gemini API key (AIza... or AQ...)"

echo
echo "[Vercel]"
prompt VERCEL_PROJECT "Vercel project name" "uniwise"

# JWT signing secrets: generated fresh on every deploy.
SECRET_KEY=$(openssl rand -hex 32)
REFRESH_SECRET_KEY=$(openssl rand -hex 32)

SB_HOST="${SB_POOL_AWS}-${SB_REGION}.pooler.supabase.com"
DATABASE_URL="postgresql://postgres.${SB_PROJECT_REF}:${SB_DB_PASS}@${SB_HOST}:5432/postgres"
SUPABASE_URL="https://${SB_PROJECT_REF}.supabase.co"
API_URL="https://${HF_USER}-${HF_SPACE_NAME}.hf.space"

# ── HF helpers ──────────────────────────────────────────────────────────────
hf_create_space() {
  curl -s -X POST https://huggingface.co/api/repos/create \
    -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
    -d "{\"name\":\"${HF_SPACE_NAME}\",\"organization\":\"${HF_USER}\",\"type\":\"space\",\"sdk\":\"docker\",\"private\":false}" \
    | head -c 200; echo
}
hf_push_secret() {
  curl -s -X POST "https://huggingface.co/api/spaces/${HF_USER}/${HF_SPACE_NAME}/secrets" \
    -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
    --data-raw "$1" > /dev/null
}
hf_restart() {
  curl -s -X POST "https://huggingface.co/api/spaces/${HF_USER}/${HF_SPACE_NAME}/restart" \
    -H "Authorization: Bearer $HF_TOKEN" > /dev/null
}

echo
echo "==> 1/6  Create HF Space ${HF_USER}/${HF_SPACE_NAME}"
hf_create_space || true   # 409 on re-run is fine

echo "==> 2/6  Push HF Space secrets"
hf_push_secret "{\"key\":\"DATABASE_URL\",\"value\":\"${DATABASE_URL}\"}"
hf_push_secret "{\"key\":\"SUPABASE_URL\",\"value\":\"${SUPABASE_URL}\"}"
hf_push_secret "{\"key\":\"SUPABASE_SERVICE_KEY\",\"value\":\"${SB_SERVICE_KEY}\"}"
hf_push_secret "{\"key\":\"SUPABASE_BUCKET\",\"value\":\"${SB_BUCKET}\"}"
hf_push_secret "{\"key\":\"STORAGE_PROVIDER\",\"value\":\"supabase\"}"
hf_push_secret "{\"key\":\"USE_PGVECTOR\",\"value\":\"true\"}"
hf_push_secret "{\"key\":\"SECRET_KEY\",\"value\":\"${SECRET_KEY}\"}"
hf_push_secret "{\"key\":\"REFRESH_SECRET_KEY\",\"value\":\"${REFRESH_SECRET_KEY}\"}"
hf_push_secret "{\"key\":\"ALGORITHM\",\"value\":\"HS256\"}"
hf_push_secret "{\"key\":\"ACCESS_TOKEN_EXPIRE_DAYS\",\"value\":\"30\"}"
hf_push_secret "{\"key\":\"REFRESH_TOKEN_EXPIRE_DAYS\",\"value\":\"45\"}"
hf_push_secret "{\"key\":\"GROQ_API_KEY\",\"value\":\"${GROQ_KEY}\"}"
hf_push_secret "{\"key\":\"GEMINI_API_KEY\",\"value\":\"${GEMINI_KEY}\"}"
hf_push_secret "{\"key\":\"ENVIRONMENT\",\"value\":\"production\"}"
hf_push_secret "{\"key\":\"ALLOWED_ORIGINS\",\"value\":\"http://localhost:3000\"}"

echo "==> 3/6  Push backend code to HF Space"
SPACE_DIR="$(mktemp -d)/uniwise-space"
git clone "https://${HF_USER}:${HF_TOKEN}@huggingface.co/spaces/${HF_USER}/${HF_SPACE_NAME}" "$SPACE_DIR" 2>&1 | tail -3
cd "${REPO_ROOT}/backend"
find . \
  -path './.venv' -prune -o \
  -path './__pycache__' -prune -o \
  -path './data' -prune -o \
  -path './chroma_db' -prune -o \
  -name '*.pyc' -prune -o \
  -name '.env' -prune -o \
  -type f -print | while read -r f; do
    rel="${f#./}"
    mkdir -p "$SPACE_DIR/$(dirname "$rel")"
    cp "$f" "$SPACE_DIR/$rel"
  done
cd "$SPACE_DIR"
git config user.email "deploy@uniwise"
git config user.name "deploy"
git add -A
git commit -m "deploy" >/dev/null 2>&1 || echo "  (no changes to commit)"
git push origin main 2>&1 | tail -3

echo "==> 4/6  Vercel frontend deploy (project: ${VERCEL_PROJECT})"
cd "${REPO_ROOT}/frontend"
rm -rf .vercel
vercel link --yes --project "${VERCEL_PROJECT}" 2>&1 | tail -3

# Add NEXT_PUBLIC_API_URL to production + development scopes (preview asks for a branch — skip)
for env in production development; do
  # vercel env add prompts for value via stdin
  echo "$API_URL" | vercel env add NEXT_PUBLIC_API_URL "$env" >/dev/null 2>&1 || true
done

DEPLOY_OUT=$(vercel deploy --prod --yes 2>&1)
DEPLOY_URL=$(echo "$DEPLOY_OUT" | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | tail -1)
echo "  Frontend deployment URL: $DEPLOY_URL"

echo "==> 5/6  Collect Vercel aliases and wire CORS"
sleep 5
ALIASES=$(vercel alias ls 2>&1 | grep -Eo 'https://[a-z0-9-]+\.vercel\.app' | sort -u)
ORIGINS="http://localhost:3000"
for a in $ALIASES;   do ORIGINS="${ORIGINS},${a}"; done
[ -n "$DEPLOY_URL" ] && ORIGINS="${ORIGINS},${DEPLOY_URL}"
hf_push_secret "{\"key\":\"ALLOWED_ORIGINS\",\"value\":\"${ORIGINS}\"}"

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
echo "First build takes 10–15 min (torch + transformers wheels)."
echo "Poll stage:"
echo "  curl -s https://huggingface.co/api/spaces/${HF_USER}/${HF_SPACE_NAME} \\"
echo "    -H 'Authorization: Bearer <HF_TOKEN>' | python -c \"import sys,json; print(json.load(sys.stdin)['runtime']['stage'])\""
