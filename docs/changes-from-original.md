# Changes from the original project

UniLMS began as a copy of a private learning-management project, `uniwise-base`
(https://github.com/Mahad-lab/uniwise-base; private, so the link may not open for you). The comparison below is against that
project's `main` branch at commit `725401e`. UniLMS does not track the original and takes no further changes from it.

This page lists what was kept, what was removed, what was added and what was fixed. Statements about the original come from
reading its code at that commit; statements about test results come from this repository's own suite.

## Summary

| | Original | UniLMS |
|---|---|---|
| Hosting model | one institution per deployment | many institutions on one deployment, fully separated ([multi-tenancy.md](multi-tenancy.md)) |
| Accounts | three roles; a default admin `admin@admin.com` / `admin` created in every environment | three roles plus platform admin; default accounts only when `ENVIRONMENT=development` |
| AI | one Groq model through LangChain, called directly from each feature | provider-agnostic layer with ordered Groq/Gemini fallback, cooldowns, per-user limits, per-institution switches and quotas ([ai.md](ai.md)) |
| AI content | AI-generated quizzes and assignments were live immediately | drafts until a teacher publishes; hidden from students everywhere |
| Tutor | answers without sources | answers from the course PDFs with page citations, says so when the answer is not in the material |
| Handwriting verification | built in for everyone | same pipeline, as a per-institution add-on that only the platform admin enables |
| Look | blue/slate admin-template styling with gradients and a dark mode | flat warm-paper design system, light only ([../DESIGN.md](../DESIGN.md)) |

## Kept (ported)

Everything below exists in both projects. "Differences" lists what changed beyond institution scoping and the new design.

| Area | What was kept | Differences |
|---|---|---|
| Roles and login | Student, Faculty (shown as Teacher), Admin; JWT login with refresh; user management | login returns `must_change_password`; invites, CSV import, password reset, change-password, last-admin protection are new |
| Courses | catalogue, prerequisites, per-day schedules with room and time, seat limits, clash detection, enrolment, self-registration window | per-institution semester config; class meeting link |
| Rooms | registry with availability and occupancy | names unique per institution |
| Content | uploads (documents, audio, video, images), media comments, learning objectives (CLOs), weekly roadmap parsed from a course outline | uploads keyed per institution; file serving requires sign-in |
| Assessment | assignments with file submissions and grading, quizzes with auto-grading, gradebook, course analytics, student performance | `draft`/`published` status; richer insights |
| Plagiarism | typed-document similarity between submissions; quiz collusion report | typed check moved to its own module; unchanged thresholds |
| AI generation | quiz, assignment and exam-paper generation from course PDFs | teacher-only, own course, drafts, provider layer |
| AI chat | course-aware chat, role-aware (tutor for students, coach for teachers), voice transcription | citations, `not_in_material` / `out_of_scope` statuses, limits |
| Chatroom | WebSocket room per course with messages, files, pins, polls, announcements | course announcements also exist as a separate feature |
| Feedback and reviews | weekly feedback, lecture feedback, anonymous teacher reviews with disputes and admin moderation, AI summaries of feedback | summaries go through the AI layer and its quotas |
| Audit | activity log with course view and stats, session pings | institution-scoped; platform audit log is new |
| Handwriting verification | baseline enrolment, enhancement, OCR, writer verification, report, review data, settings | add-on; OCR through the LLM layer; two verifier bugs fixed ([handwriting-verification.md](handwriting-verification.md)) |
| Frontend pages | every original page has a counterpart: dashboard, courses, course, assignment, quiz, gradebook, analytics (now an Insights tab), chatroom, users, profile, schedule, rooms, semester config (now Settings), audit logs, teacher reviews, registration, forensics pages | all restyled; renamed in the menu: Dashboard → Home, Users → Members, Semester config → Settings, Audit logs → Activity log, Self registration → Join a course |

## Removed

| Removed | Why |
|---|---|
| The original product's name, logos, and hard-coded branding | UniLMS has its own name and mark. (Older commits still carry the original name: history was kept.) |
| Dark mode, gradients, glow rings, backdrop blur, generated "face" avatars (`boring-avatars`), `numeral` | replaced by the flat design system and initials avatars |
| Old UI components: dashboard widget tiles, pill tags, rounded icon tiles, animated numbers, the login form, the floating AI panel (`AIChatPanel`) | superseded by `StatStrip`, `Tabs`, `EmptyState`, `TutorPanel`, `LoginScreen` and others |
| `backend/openapi.json` (a stale generated snapshot nobody read) and the Alembic boilerplate README | the live schema is served at `/openapi.json`; the API reference is generated ([api.md](api.md)) |
| `langchain-groq`, `google-generativeai`, `pytesseract` dependencies | LLM and vision calls use plain REST through `app/core/llm.py`; OCR uses Gemini vision. The old local Tesseract path is gone: the simple OCR helper returns empty text when Tesseract is absent and falls back to Gemini |
| Default admin in production | the original created `admin@admin.com` / `admin` whenever no admin existed, in any environment |
| Unauthenticated file serving (`GET /api/files/...`) | the original served any stored file to anyone who knew the path; it now needs a token and an institution-ownership check |
| SQLAdmin outside development | the original mounted `/admin` always (it only skipped registering views in production); SQLAdmin has no authentication and showed every row |
| Earlier deployment details in the deploy docs (hostnames, project references) | replaced by [deployment.md](deployment.md) and a generic `deploy.sh` |

Material that existed only in the original's *earlier history* (project presentation and demo files, local database dumps, generated reports,
secrets that had been committed) was removed from this repository's history, not just from its latest tree. Two things from that early history **remain** in this
repository's older commits and are not in the current tree: a prototype standalone `chatbot/` folder and a bundled copy of a third-party dashboard
template (`admin-one-react-tailwind-master/`, which carries its own licence file).

## Added

- **Multi-institution platform:** institutions, platform admin role and console, per-institution limits, suspension and deletion, audited "enter institution" support sessions, self-serve signup (switchable). [multi-tenancy.md](multi-tenancy.md)
- **Institution admin controls:** member management (create, edit, roles, deactivate, reset, invites, CSV import with dry run), settings (profile, logo, time zone, AI switch, semester and registration), usage, CSV exports, first-run checklist.
- **Add-ons:** a registry and gate for per-institution entitlements; handwriting verification is the first.
- **AI layer:** `core/llm.py` with ordered Groq/Gemini chains per task, cooldown on rate limits, token-budget trimming, JSON helper, vision; per-user rate limits; per-institution switches and daily quota; usage accounting.
- **Cited tutor** with `answer` / `not_in_material` / `out_of_scope` replies; **draft-and-publish** for AI quizzes and assignments; **practice quizzes** for students.
- **Announcements** per course; **class meeting links**; **notifications**; **global search** (role-aware); **insights** for admins, teachers and students ([insights.md](insights.md)).
- **Demo-data command** (`python -m app.seeders.demo`) with three fictional institutions, ten weeks of activity and generated course PDFs.
- **Security and quality:** institution-scoped queries enforced in the ORM layer; path guard; per-IP limits on login, signup and invites; JWT claims checked against the database; type errors fail the frontend build.
- **Docs and tooling:** generated API and data-model reference with tests that fail when they drift; cross-institution attack script; Postgres migration tests.
- **Frontend:** new design system and logo; course page as tabs; Platform console; Settings; Members; Insights; command-palette search; notification bell; branded sign-in per institution (`/i/<slug>`).

## Fixed along the way

Found while reworking the code (tests cover the backend ones):

- Correct answers were set to `NULL` on live ORM objects before students saw a quiz, so listing two or more quizzes could issue an `UPDATE` that erased them.
- AI-generated assignments always got the default total marks because the generator passed a wrong field name.
- Manually created assignments silently dropped `difficulty` and `is_coding_assignment`.
- The quiz-generation endpoint turned a `403` into a `404`.
- With local storage, uploaded PDFs were never found for indexing (path prefix mismatch), so the tutor saw no material; background indexing and on-demand indexing could race.
- The HTTP error handler dropped `Retry-After` and `WWW-Authenticate` headers; validators that raised `ValueError` turned a `422` into a `500`; some `500` responses leaked exception text.
- `RoleChecker` returned `None`, so handlers that used it to obtain the user received nothing (the original handwriting-settings update would have crashed).
- The chatroom WebSocket let an admin join any course room by id, and several write routes accepted ids from other scopes (now closed by the tenancy layer).
- Handwriting: verification compared a binarised baseline copy with a raw submission (no separation between writers), the skew check read slanted strokes as page rotation, OCR status reported "completed" with no text, and a resubmission ran the analysis twice.
- Room names and the semester configuration were global; they are now per institution.
- `last_login_at` was never recorded for refresh, invite acceptance and signup.
- Frontend: a stale enrolment flag hid a student's own submission on first load; several icon-only buttons had lost their labels; a hook-order bug in the chat file card; charts lost their axes when options were overridden; fractional "days left".

## Known gaps carried over or introduced

- Handwriting settings are stored but not applied by the pipeline; the MobileNet branch is disabled; the model was only checked on synthetic handwriting.
- Access inside an institution is sometimes by role only: any teacher can enter any course chatroom and open any student's handwriting report; media comments, learning objectives and the roadmap are readable by any member ([roles-and-permissions.md](roles-and-permissions.md)).
- AI system prompts still say "university" in places.
- Background jobs, rate limits, WebSocket rooms and model cooldowns are in-process, so the backend must run as one process.
- No license file yet.
