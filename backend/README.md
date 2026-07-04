---
title: UniWise Backend
emoji: 🎓
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

UniWise FastAPI backend. The YAML frontmatter above is required by Hugging Face Spaces (Docker SDK, port 7860) — do not remove it.

Local development lives in the repo root: see the root `README.md` (run/test/migrate commands), `DEPLOYMENT.md` (production architecture), and `documentation/` (per-feature docs). Quick start: `cp .env.example .env`, fill it, then `./start.sh` (or `start.cmd` on Windows) — runs `alembic upgrade head` and serves on `:8000`.
