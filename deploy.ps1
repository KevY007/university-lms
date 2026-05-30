# UniWise full deploy: Supabase + Hugging Face Space + Vercel
# Mirrors DEPLOYMENT.md. Re-runnable.
#
# Default: prompts for every credential live. Press Enter to accept the value
# shown in [brackets] (auto-loaded from keys/*.env when those files exist).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File deploy.ps1            # prompts
#   powershell -ExecutionPolicy Bypass -File deploy.ps1 -Keys      # no prompts (use keys/)
#   Or double-click deploy.bat.
#
# Prereqs:
#   - git, curl, python (any 3.x)
#   - Node + npm (Vercel CLI runs via `npx -y vercel@latest` if not installed)
#   - `vercel login` already done once on this machine (script will prompt if not)

param([switch]$Keys)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$KeysDir  = Join-Path $RepoRoot "keys"
$NoPrompt = [bool]$Keys

function Load-EnvFile([string]$Path) {
  if (-not (Test-Path $Path)) { return }
  Get-Content -LiteralPath $Path | ForEach-Object {
    $line = $_
    if ($line -match '^\s*#' -or $line -match '^\s*$') { return }
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
      $k = $Matches[1]; $v = $Matches[2].Trim()
      if ($v -match '^"(.*)"$' -or $v -match "^'(.*)'$") { $v = $Matches[1] }
      Set-Variable -Scope Script -Name $k -Value $v
    }
  }
}

function Read-Plain([string]$Msg, [string]$Default = "") {
  if ($script:NoPrompt) {
    if (-not $Default) { Write-Host "ERROR: -Keys mode but value missing" -ForegroundColor Red; exit 1 }
    return $Default
  }
  if ($Default) { $val = Read-Host "  $Msg [$Default]" } else { $val = Read-Host "  $Msg" }
  if (-not $val) { return $Default }
  return $val
}

function Read-SecretPrompt([string]$Msg, [string]$Default = "") {
  if ($script:NoPrompt) {
    if (-not $Default) { Write-Host "ERROR: -Keys mode but secret missing" -ForegroundColor Red; exit 1 }
    return $Default
  }
  $hint = if ($Default) { "  $Msg [press Enter to use saved value]" } else { "  $Msg" }
  $sec = Read-Host $hint -AsSecureString
  $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try   { $val = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
  finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
  if (-not $val -and $Default) { return $Default }
  return $val
}

function New-Hex32 {
  $bytes = New-Object byte[] 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  ($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
}

# ── auto-load defaults from keys/ (used as prompt defaults) ────────────────
Load-EnvFile (Join-Path $KeysDir "backend.env")
Load-EnvFile (Join-Path $KeysDir "frontend.env")
Load-EnvFile (Join-Path $KeysDir "deploy.env")

function GetD([string]$Name, [string]$Fallback = "") {
  $v = Get-Variable -Name $Name -ValueOnly -Scope Script -ErrorAction SilentlyContinue
  if ($v) { return $v } else { return $Fallback }
}

$D_HF_USER                    = GetD "HF_USER"
$D_HF_TOKEN                   = GetD "HF_TOKEN"
$D_HF_SPACE_NAME              = GetD "HF_SPACE_NAME" "uniwise-backend"
$D_VERCEL_PROJECT             = GetD "VERCEL_PROJECT" "uniwise"
$D_DATABASE_URL               = GetD "DATABASE_URL"
$D_SUPABASE_URL               = GetD "SUPABASE_URL"
$D_SUPABASE_SERVICE_KEY       = GetD "SUPABASE_SERVICE_KEY"
$D_SUPABASE_BUCKET            = GetD "SUPABASE_BUCKET" "files"
$D_STORAGE_PROVIDER           = GetD "STORAGE_PROVIDER" "supabase"
$D_USE_PGVECTOR               = GetD "USE_PGVECTOR" "true"
$D_SECRET_KEY                 = GetD "SECRET_KEY"
$D_REFRESH_SECRET_KEY         = GetD "REFRESH_SECRET_KEY"
$D_ALGORITHM                  = GetD "ALGORITHM" "HS256"
$D_ACCESS_TOKEN_EXPIRE_DAYS   = GetD "ACCESS_TOKEN_EXPIRE_DAYS" "30"
$D_REFRESH_TOKEN_EXPIRE_DAYS  = GetD "REFRESH_TOKEN_EXPIRE_DAYS" "45"
$D_GROQ_API_KEY               = GetD "GROQ_API_KEY"
$D_GEMINI_API_KEY             = GetD "GEMINI_API_KEY"
$D_ENVIRONMENT                = GetD "ENVIRONMENT" "production"
$D_ALLOWED_ORIGINS            = GetD "ALLOWED_ORIGINS" "http://localhost:3000"
$D_NEXT_PUBLIC_API_URL        = GetD "NEXT_PUBLIC_API_URL"

Write-Host "=========================================="
Write-Host " UniWise deploy - Supabase + HF + Vercel"
Write-Host "=========================================="
if ($NoPrompt) {
  Write-Host "  -Keys mode: using $KeysDir\*.env without prompts"
} else {
  Write-Host "  Prompts shown below. Press Enter to accept [bracketed defaults]."
  Write-Host "  Defaults are auto-loaded from $KeysDir\*.env when present."
}
Write-Host

Write-Host "[Hugging Face]"
$HF_USER       = Read-Plain        "HF username"             $D_HF_USER
$HF_SPACE_NAME = Read-Plain        "HF Space name"           $D_HF_SPACE_NAME
$HF_TOKEN      = Read-SecretPrompt "HF write token (hf_...)" $D_HF_TOKEN

Write-Host
Write-Host "[Supabase]"
$DATABASE_URL         = Read-SecretPrompt "DATABASE_URL (postgresql://...pooler.supabase.com:5432/postgres)" $D_DATABASE_URL
$SUPABASE_URL         = Read-Plain        "SUPABASE_URL (https://<ref>.supabase.co)"                          $D_SUPABASE_URL
$SUPABASE_SERVICE_KEY = Read-SecretPrompt "Supabase service_role JWT"                                         $D_SUPABASE_SERVICE_KEY
$SUPABASE_BUCKET      = Read-Plain        "Storage bucket name"                                               $D_SUPABASE_BUCKET

if ($DATABASE_URL -like "*%*") {
  Write-Host "ERROR: DATABASE_URL contains '%' - alembic configparser will reject it." -ForegroundColor Red
  exit 1
}

Write-Host
Write-Host "[Runtime / JWT]"
$SECRET_KEY                = Read-SecretPrompt "JWT SECRET_KEY (32-byte hex)"          $D_SECRET_KEY
$REFRESH_SECRET_KEY        = Read-SecretPrompt "JWT REFRESH_SECRET_KEY (32-byte hex)"  $D_REFRESH_SECRET_KEY
$ALGORITHM                 = Read-Plain        "JWT algorithm"                          $D_ALGORITHM
$ACCESS_TOKEN_EXPIRE_DAYS  = Read-Plain        "ACCESS_TOKEN_EXPIRE_DAYS"               $D_ACCESS_TOKEN_EXPIRE_DAYS
$REFRESH_TOKEN_EXPIRE_DAYS = Read-Plain        "REFRESH_TOKEN_EXPIRE_DAYS"              $D_REFRESH_TOKEN_EXPIRE_DAYS
$STORAGE_PROVIDER          = Read-Plain        "STORAGE_PROVIDER"                       $D_STORAGE_PROVIDER
$USE_PGVECTOR              = Read-Plain        "USE_PGVECTOR"                           $D_USE_PGVECTOR
$ENVIRONMENT               = Read-Plain        "ENVIRONMENT"                            $D_ENVIRONMENT

if (-not $SECRET_KEY)         { $SECRET_KEY         = New-Hex32; Write-Host "  (generated fresh SECRET_KEY)" }
if (-not $REFRESH_SECRET_KEY) { $REFRESH_SECRET_KEY = New-Hex32; Write-Host "  (generated fresh REFRESH_SECRET_KEY)" }

Write-Host
Write-Host "[LLM providers]"
$GROQ_API_KEY   = Read-SecretPrompt "Groq API key (gsk_...)"            $D_GROQ_API_KEY
$GEMINI_API_KEY = Read-SecretPrompt "Gemini API key (AIza... or AQ...)" $D_GEMINI_API_KEY

Write-Host
Write-Host "[Frontend / Vercel]"
$VERCEL_PROJECT = Read-Plain "Vercel project name" $D_VERCEL_PROJECT
if (-not $D_NEXT_PUBLIC_API_URL) { $D_NEXT_PUBLIC_API_URL = "https://$HF_USER-$HF_SPACE_NAME.hf.space" }
$NEXT_PUBLIC_API_URL = Read-Plain "Backend URL for frontend (NEXT_PUBLIC_API_URL)" $D_NEXT_PUBLIC_API_URL

$ALLOWED_ORIGINS = $D_ALLOWED_ORIGINS
$API_URL = $NEXT_PUBLIC_API_URL

# ── vercel CLI: use global if present, else npx (no install required) ─────
$VercelBin = $null
try { $VercelBin = (Get-Command vercel -ErrorAction Stop).Source } catch {}
if ($VercelBin) { Write-Host; Write-Host "  vercel CLI found on PATH" }
else            { Write-Host; Write-Host "  vercel CLI not on PATH - using 'npx -y vercel@latest' (no install needed)" }

function Invoke-Vercel { param([Parameter(ValueFromRemainingArguments=$true)]$Rest)
  if ($VercelBin) { & $VercelBin @Rest }
  else            { & npx -y vercel@latest @Rest }
}

# Ensure logged into Vercel.
$null = Invoke-Vercel whoami 2>&1
if ($LASTEXITCODE -ne 0) {
  Write-Host "  Not logged into Vercel. Launching 'vercel login'..."
  Invoke-Vercel login
}

# ── HF helpers ─────────────────────────────────────────────────────────────
$HFHeaders = @{ Authorization = "Bearer $HF_TOKEN"; "Content-Type" = "application/json" }

function HF-CreateSpace {
  $body = @{ name = $HF_SPACE_NAME; organization = $HF_USER; type = "space"; sdk = "docker"; private = $false } | ConvertTo-Json -Compress
  try   { Invoke-RestMethod -Method Post -Uri "https://huggingface.co/api/repos/create" -Headers $HFHeaders -Body $body | Out-Null }
  catch { Write-Host "  (space create returned $($_.Exception.Response.StatusCode) - likely already exists, continuing)" }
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
HF-PushSecret "DATABASE_URL"              $DATABASE_URL
HF-PushSecret "SUPABASE_URL"              $SUPABASE_URL
HF-PushSecret "SUPABASE_SERVICE_KEY"      $SUPABASE_SERVICE_KEY
HF-PushSecret "SUPABASE_BUCKET"           $SUPABASE_BUCKET
HF-PushSecret "STORAGE_PROVIDER"          $STORAGE_PROVIDER
HF-PushSecret "USE_PGVECTOR"              $USE_PGVECTOR
HF-PushSecret "SECRET_KEY"                $SECRET_KEY
HF-PushSecret "REFRESH_SECRET_KEY"        $REFRESH_SECRET_KEY
HF-PushSecret "ALGORITHM"                 $ALGORITHM
HF-PushSecret "ACCESS_TOKEN_EXPIRE_DAYS"  $ACCESS_TOKEN_EXPIRE_DAYS
HF-PushSecret "REFRESH_TOKEN_EXPIRE_DAYS" $REFRESH_TOKEN_EXPIRE_DAYS
HF-PushSecret "GROQ_API_KEY"              $GROQ_API_KEY
HF-PushSecret "GEMINI_API_KEY"            $GEMINI_API_KEY
HF-PushSecret "ENVIRONMENT"               $ENVIRONMENT
HF-PushSecret "ALLOWED_ORIGINS"           $ALLOWED_ORIGINS

Write-Host "==> 3/6  Push backend code to HF Space"
$SpaceDir = Join-Path $env:TEMP ("uniwise-space-" + [guid]::NewGuid().ToString('N').Substring(0,8))
& git clone "https://$HF_USER`:$HF_TOKEN@huggingface.co/spaces/$HF_USER/$HF_SPACE_NAME" $SpaceDir 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }

$BackendDir   = Join-Path $RepoRoot "backend"
$excludeDirs  = @(".venv", "__pycache__", "data", "chroma_db", ".pytest_cache", "htmlcov")
$excludeFiles = @(".env", ".coverage", "coverage.xml")
$files = Get-ChildItem -Path $BackendDir -Recurse -File | Where-Object {
  $rel = $_.FullName.Substring($BackendDir.Length + 1)
  $parts = $rel -split '[\\/]'
  if ($excludeFiles -contains $_.Name) { return $false }
  if ($_.Extension -eq ".pyc") { return $false }
  foreach ($p in $parts) { if ($excludeDirs -contains $p) { return $false } }
  return $true
}
foreach ($f in $files) {
  $rel  = $f.FullName.Substring($BackendDir.Length + 1)
  $dest = Join-Path $SpaceDir $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
  Copy-Item -Path $f.FullName -Destination $dest -Force
}
Push-Location $SpaceDir
& git config user.email "deploy@uniwise" | Out-Null
& git config user.name  "deploy"          | Out-Null
& git add -A
try { & git commit -m "deploy" 2>&1 | Out-Null } catch { Write-Host "  (no changes to commit)" }
& git push origin main 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }
Pop-Location

Write-Host "==> 4/6  Vercel frontend deploy (project: $VERCEL_PROJECT)"
Push-Location (Join-Path $RepoRoot "frontend")
if (Test-Path .vercel) { Remove-Item -Recurse -Force .vercel }
Invoke-Vercel link --yes --project $VERCEL_PROJECT 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "  $_" }

# rm+add pattern + --value flag avoids stdin pipe / quote-stripping bugs.
foreach ($scope in @("production", "development")) {
  try { Invoke-Vercel env rm NEXT_PUBLIC_API_URL $scope --yes 2>&1 | Out-Null } catch {}
  Invoke-Vercel env add NEXT_PUBLIC_API_URL $scope --value $API_URL --no-sensitive --yes 2>&1 | Out-Null
}

$DEPLOY_OUT = Invoke-Vercel deploy --prod --yes --force 2>&1 | Out-String
$DEPLOY_URL = ([regex]::Matches($DEPLOY_OUT, "https://[a-z0-9-]+\.vercel\.app") | Select-Object -Last 1).Value
Write-Host "  Frontend deployment URL: $DEPLOY_URL"

Write-Host "==> 5/6  Collect Vercel aliases and wire CORS"
$AliasOut = Invoke-Vercel alias ls 2>&1 | Out-String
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
