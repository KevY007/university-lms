UniWise deployment

Three things get deployed: the database on Supabase, the backend on a Hugging Face
Space (Docker), the frontend on Vercel.


1. Supabase (database + file storage)

Create a project. Save the database password, it is only shown once.
Create a Storage bucket named "files" with public turned OFF.
Connection string: Settings > Database > Connection string > "Session pooler" (port 5432).
Do not use the transaction pooler on port 6543. Alembic runs DDL and needs session mode.
If the generated password contains a "%", reset it to one without. Alembic reads its
config through Python's configparser, which treats "%" as interpolation and crashes on boot.
SUPABASE_URL and the service_role key come from Settings > API.


2. Backend (Hugging Face Space)

Create a Space with SDK = Docker.
Push the contents of backend/ into the Space repo. Just backend/, not the whole repo.
Keep backend/README.md. Its YAML frontmatter is what tells the Space to build with
Docker on port 7860. Removing it breaks the deploy.
Migrations run themselves: the Dockerfile runs "alembic upgrade head" on every boot.
The first build takes 10-15 minutes, it compiles torch and transformers.

Set these in Space Settings > Variables and secrets:

  DATABASE_URL                Supabase session pooler URL (port 5432)
  SUPABASE_URL                https://<project-ref>.supabase.co
  SUPABASE_SERVICE_KEY        service_role JWT, Supabase Settings > API
  SUPABASE_BUCKET             files
  STORAGE_PROVIDER            supabase
  USE_PGVECTOR                true
  SECRET_KEY                  openssl rand -hex 32
  REFRESH_SECRET_KEY          openssl rand -hex 32
  ALGORITHM                   HS256
  ACCESS_TOKEN_EXPIRE_DAYS    30
  REFRESH_TOKEN_EXPIRE_DAYS   45
  GROQ_API_KEY                https://console.groq.com/keys
  GEMINI_API_KEY              https://aistudio.google.com/apikey
  ENVIRONMENT                 production
  ALLOWED_ORIGINS             your Vercel URLs, comma separated


3. Frontend (Vercel)

Import the repo and set the root directory to "frontend".
Set one variable, on Production and Development:

  NEXT_PUBLIC_API_URL         https://<user>-<space>.hf.space

It is baked into the bundle at build time, so redeploy after changing it.
Skip the Preview scope. The Vercel CLI prompts for a branch name there and hangs
when scripted.


4. CORS

ALLOWED_ORIGINS on the Space must list every frontend origin, comma separated:
the production URL, any preview URLs, and http://localhost:3000 if you point a local
frontend at the deployed backend. Wildcards do not work, the backend sends credentials
so browsers reject "*".


Verify

Open https://<space>.hf.space/docs and check it loads.
Log in on the Vercel URL.


Current deployment

  frontend   https://example-frontend.vercel.app
  backend    https://example-backend.hf.space
  supabase   project ***REMOVED-SUPABASE-PROJECT-REF***


Doing it in one command

deploy.sh at the repo root automates steps 2 to 4: creates the Space, pushes the
secrets, pushes the code, deploys the frontend, then wires ALLOWED_ORIGINS and
restarts. It assumes the Supabase project and bucket already exist, and it asks for
every value it needs. Run "./deploy.sh", or "./deploy.sh --keys" to read them from
gitignored keys/*.env files instead.


If it is down

The free Space sleeps when idle and Supabase pauses after inactivity. Wake Supabase
first, then restart the Space. The backend does not recover on its own once the
database connection has died.
