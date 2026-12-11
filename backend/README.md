---
title: University LMS Backend
emoji: 🎓
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

University LMS FastAPI backend. The YAML frontmatter above is required by Hugging Face Spaces
(Docker SDK, port 7860) — do not remove it, the Space will not start without it.

Local development lives in the repo root: see `README.md` for how to run, test and
migrate, and `deploy.md` for deployment. Quick start: `cp .env.example .env`, fill it in,
then `./start.sh` (or `start.cmd` on Windows) — applies migrations and serves on `:8000`.
