# UniWise Frontend

Next.js 15 (App Router) frontend for the UniWise LMS. Talks to the FastAPI backend over REST + WebSocket; all API access goes through `src/lib/api.ts`.

## Run it locally

Prereqs: Node 18+, npm, a running backend (local `:8000` or the deployed Space).

```bash
cp .env.example .env        # then set NEXT_PUBLIC_API_URL
npm install
npm run dev                 # http://localhost:3000
```

`NEXT_PUBLIC_API_URL` is baked into the bundle at build time — change it, rebuild.

## Route map (`src/app/`)

| Route | Purpose |
|---|---|
| `/` (`page.tsx`) | redirects to `/dashboard` |
| `login/` | login form |
| `dashboard/` | role-aware dashboard + the global app shell (`dashboard/_components`: AsideMenu, NavBar, UserAvatar) + forensics review UI (`dashboard/forensics/`) |
| `courses/` | course list → `[courseId]` course page (materials, chatbot, roadmap, feedback tabs) + sub-routes: `assignments/`, `quizzes/`, `chatroom/`, `analytics/`, `gradebook/` |
| `profile/` | own profile + handwriting baseline enrollment |
| `schedule/` | weekly schedule / registration |
| `users/` | admin user management |

## Conventions

- **`src/lib/api.ts`** — single API client: `API_BASE_URL`, every fetch call, every shared type. Never hardcode the backend origin in a page; import `API_BASE_URL`.
- **`src/app/_components/`** — shared UI kit (Buttons, CardBox, FormField, Icon, …).
- **Per-route folders** — `_components/`, `_stores/` (Zustand), `_interfaces/` local to the route that owns them.
- **Styling** — Tailwind; global css in `src/app/css/`.

## Production

Deployed on Vercel (project `uniwise`); see [`../DEPLOYMENT.md`](../DEPLOYMENT.md). Build currently runs with `typescript.ignoreBuildErrors` / `eslint.ignoreDuringBuilds` (see `next.config.ts`). Feature docs live in [`../documentation/`](../documentation/README.md).
