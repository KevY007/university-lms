# UniWise full deploy: Supabase + Hugging Face Space + Vercel
# Mirrors DEPLOYMENT.md exactly. Re-runnable.
#
# Usage (PowerShell):
#   powershell -ExecutionPolicy Bypass -File share\deploy.ps1
# Or just double-click share\deploy.bat.
#
# Prereqs on the box running this:
#   - git, curl, python (any 3.x), Vercel CLI (`npm i -g vercel`, then `vercel login`)
#
# Prompts for every credential at runtime. Nothing is hard-coded.

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

function Read-Plain([string]$Msg, [string]$Default = "") {
  if ($Default) { $val = Read-Host "  $Msg [$Default]" } else { $val = Read-Host "  $Msg" }
  if (-not $val) { return $Default }
  return $val
}
function Read-Secret([string]$Msg) {
  $sec = Read-Host "  $Msg" -AsSecureString
  $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try   { return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
  finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

Write-Host "=========================================="
Write-Host " UniWise deploy — Supabase + HF + Vercel"
Write-Host "=========================================="
Write-Host

Write-Host "[Hugging Face]"
$HF_USER       = Read-Plain  "HF username"
$HF_SPACE_NAME = Read-Plain  "HF Space name" "uniwise-backend"
$HF_TOKEN      = Read-Secret "HF write token (hf_...)"

Write-Host
Write-Host "[Supabase]"
$SB_PROJECT_REF  = Read-Plain  "Project ref (e.g. mkaapksizwebhzckwyho)"
$SB_REGION       = Read-Plain  "Pooler region (e.g. eu-west-3)"
$SB_POOL_AWS     = Read-Plain  "Pooler aws prefix" "aws-0"
$SB_DB_PASS      = Read-Secret "Database password (raw — no URL encoding)"
$SB_SERVICE_KEY  = Read-Secret "service_role JWT"
$SB_BUCKET       = Read-Plain  "Storage bucket name" "files"

if ($SB_DB_PASS -like "*%*") {
  Write-Host "ERROR: password contains '%' — alembic configparser will reject it." -ForegroundColor Red
  Write-Host "Reset the password in Supabase to one without '%' and retry."
  exit 1
}

Write-Host
Write-Host "[LLM providers]"
$GROQ_KEY    = Read-Secret "Groq API key (gsk_...)"
$GEMINI_KEY  = Read-Secret "Gemini API key (AIza... or AQ...)"

Write-Host
Write-Host "[Vercel]"
$VERCEL_PROJECT = Read-Plain "Vercel project name" "uniwise"

# JWT signing secrets — generated fresh
function New-Hex32 {
  $bytes = New-Object byte[] 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  ($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
}
$SECRET_KEY         = New-Hex32
$REFRESH_SECRET_KEY = New-Hex32

$SB_HOST      = "$SB_POOL_AWS-$SB_REGION.pooler.supabase.com"
$DATABASE_URL = "postgresql://postgres.$SB_PROJECT_REF`:$SB_DB_PASS@$SB_HOST`:5432/postgres"
$SUPABASE_URL = "https://$SB_PROJECT_REF.supabase.co"
$API_URL      = "https://$HF_USER-$HF_SPACE_NAME.hf.space"

$HFHeaders = @{ Authorization = "Bearer $HF_TOKEN"; "Content-Type" = "application/json" }

function HF-CreateSpace {
  $body = @{ name = $HF_SPACE_NAME; organization = $HF_USER; type = "space"; sdk = "docker"; private = $false } | ConvertTo-Json -Compress
  try   { Invoke-RestMethod -Method Post -Uri "https://huggingface.co/api/repos/create" -Headers $HFHeaders -Body $body | Out-Null }
  catch { Write-Host "  (space create returned $($_.Exception.Response.StatusCode) — likely already exists, continuing)" }
}
function HF-PushSecret([string]$Key, [string]$Value) {
  $body = @{ key = $Key; value = $Value } | ConvertTo-Json -Compress
  Invoke-RestMethod -Method Post -Uri "https://huggingface.co/api/spaces/$HF_USER/$HF_SPACE_NAME/secrets" -Headers $HFHeaders -Body $body | Out-Null
}
function HF-Restart {
  Invoke-RestMethod -Method Post -Uri "https://huggingface.co/api/spaces/$HF_USER/$HF_SPACE_NAME/restart" -Headers $HFHeaders | Out-Null
}

Write-Host
Write-Host "==> 1/6  Create HF Space $HF_USER/$HF_SPACE_NAME"
HF-CreateSpace

Write-Host "==> 2/6  Push HF Space secrets"
HF-PushSecret "DATABASE_URL"             $DATABASE_URL
HF-PushSecret "SUPABASE_URL"             $SUPABASE_URL
HF-PushSecret "SUPABASE_SERVICE_KEY"     $SB_SERVICE_KEY
HF-PushSecret "SUPABASE_BUCKET"          $SB_BUCKET
HF-PushSecret "STORAGE_PROVIDER"         "supabase"
HF-PushSecret "USE_PGVECTOR"             "true"
HF-PushSecret "SECRET_KEY"               $SECRET_KEY
HF-PushSecret "REFRESH_SECRET_KEY"       $REFRESH_SECRET_KEY
HF-PushSecret "ALGORITHM"                "HS256"
HF-PushSecret "ACCESS_TOKEN_EXPIRE_DAYS" "30"
HF-PushSecret "REFRESH_TOKEN_EXPIRE_DAYS" "45"
HF-PushSecret "GROQ_API_KEY"             $GROQ_KEY
HF-PushSecret "GEMINI_API_KEY"           $GEMINI_KEY
HF-PushSecret "ENVIRONMENT"              "production"
HF-PushSecret "ALLOWED_ORIGINS"          "http://localhost:3000"

Write-Host "==> 3/6  Push backend code to HF Space"
$SpaceDir = Join-Path $env:TEMP "uniwise-space-$([guid]::NewGuid().ToString('N').Substring(0,8))"
git clone "https://$HF_USER`:$HF_TOKEN@huggingface.co/spaces/$HF_USER/$HF_SPACE_NAME" $SpaceDir 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }

$BackendDir = Join-Path $RepoRoot "backend"
$exclude = @(".venv", "__pycache__", "data", "chroma_db")
$files = Get-ChildItem -Path $BackendDir -Recurse -File | Where-Object {
  $rel = $_.FullName.Substring($BackendDir.Length + 1)
  $parts = $rel -split '[\\/]'
  if ($_.Name -eq ".env" -or $_.Extension -eq ".pyc") { return $false }
  foreach ($p in $parts) { if ($exclude -contains $p) { return $false } }
  return $true
}
foreach ($f in $files) {
  $rel  = $f.FullName.Substring($BackendDir.Length + 1)
  $dest = Join-Path $SpaceDir $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
  Copy-Item -Path $f.FullName -Destination $dest -Force
}
Push-Location $SpaceDir
git config user.email "deploy@uniwise"  | Out-Null
git config user.name  "deploy"          | Out-Null
git add -A
try   { git commit -m "deploy" 2>&1 | Out-Null }
catch { Write-Host "  (no changes to commit)" }
git push origin main 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }
Pop-Location

Write-Host "==> 4/6  Vercel frontend deploy (project: $VERCEL_PROJECT)"
Push-Location (Join-Path $RepoRoot "frontend")
if (Test-Path .vercel) { Remove-Item -Recurse -Force .vercel }
vercel link --yes --project $VERCEL_PROJECT 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }

foreach ($scope in @("production", "development")) {
  try { $API_URL | vercel env add NEXT_PUBLIC_API_URL $scope 2>&1 | Out-Null } catch {}
}

$DEPLOY_OUT = vercel deploy --prod --yes 2>&1 | Out-String
$DEPLOY_URL = ([regex]::Matches($DEPLOY_OUT, "https://[a-z0-9-]+\.vercel\.app") | Select-Object -Last 1).Value
Write-Host "  Frontend deployment URL: $DEPLOY_URL"

Write-Host "==> 5/6  Collect Vercel aliases and wire CORS"
Start-Sleep -Seconds 5
$AliasOut = vercel alias ls 2>&1 | Out-String
$Aliases  = [regex]::Matches($AliasOut, "https://[a-z0-9-]+\.vercel\.app") | ForEach-Object { $_.Value } | Sort-Object -Unique
$OriginList = @("http://localhost:3000") + $Aliases
if ($DEPLOY_URL) { $OriginList += $DEPLOY_URL }
$ORIGINS = ($OriginList | Sort-Object -Unique) -join ","
HF-PushSecret "ALLOWED_ORIGINS" $ORIGINS
Pop-Location

Write-Host "==> 6/6  Restart HF Space"
HF-Restart

Write-Host
Write-Host "=========================================="
Write-Host " DONE"
Write-Host "=========================================="
Write-Host "  Backend:        $API_URL"
Write-Host "  Backend /docs:  $API_URL/docs"
Write-Host "  Frontend:       $DEPLOY_URL"
Write-Host "  HF logs:        https://huggingface.co/spaces/$HF_USER/$HF_SPACE_NAME`?logs=container"
Write-Host "  Vercel:         https://vercel.com/dashboard"
Write-Host
Write-Host "First build takes 10-15 min (torch + transformers wheels)."
