---
title: UniLMS Backend
emoji: 🎓
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

UniLMS FastAPI backend. The YAML front matter above is required by Hugging Face Spaces
(Docker SDK, port 7860); do not remove it, the Space will not start without it.

Everything else is documented in the repository's `docs/` folder:

- run, test and migrate locally: `docs/development.md` and the root `README.md`
- deploy (Supabase + Hugging Face Space + Vercel, or self-host): `docs/deployment.md`
- configuration: the environment-variable tables in the root `README.md` and `backend/.env.example`

Quick start (from a checkout of the full repository): `cp .env.example .env`, fill it in, then `./start.sh`
(`start.cmd` on Windows). It installs from the lock file, applies migrations and serves on `:8000`.
