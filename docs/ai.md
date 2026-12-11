# AI features

UniLMS uses large language models for four things: the course **tutor** (and the teacher-side **coach**), **generation** of
quizzes, assignments and exam papers, **practice quizzes** for students, and short summaries (feedback and review
digests, outline parsing). The handwriting add-on also uses a vision model for OCR ([handwriting-verification.md](handwriting-verification.md)).
Everything goes through one layer, `backend/app/core/llm.py`, built for **free-tier** limits.

## Providers and model chains

Two providers are supported, called over plain REST (no vendor SDKs):

| Provider | Key | Used for |
|---|---|---|
| `groq` (Groq, OpenAI-compatible API) | `GROQ_API_KEY` | tutor chat, fast checks, generation fallback; voice transcription for the tutor uses Groq Whisper directly |
| `gemini` (Google AI Studio) | `GEMINI_API_KEY` | generation, tutor fallback, handwriting OCR (vision) |

A **task** maps to an ordered `provider:model` list. The first model that answers wins. Defaults (override with the env
vars shown; comma-separated, tried in order):

| Task | Env var | Default chain | Why |
|---|---|---|---|
| `chat` (tutor and coach) | `LLM_CHAT_MODELS` | `groq:qwen/qwen3.8-27b`, `gemini:gemini-3.5-flash-lite`, `groq:openai/gpt-oss-20b` | qwen answers in about 0.4–1 s but has a tiny output allowance on Groq's free tier; flash-lite is the fallback |
| `generation` (quiz, assignment, exam) | `LLM_GENERATION_MODELS` | `gemini:gemini-3.5-flash`, `groq:openai/gpt-oss-120b`, `gemini:gemini-3.5-flash-lite` | long structured output; Gemini flash has a large output limit |
| `fast` (short checks, summaries) | `LLM_FAST_MODELS` | `groq:openai/gpt-oss-20b`, `gemini:gemini-3.5-flash-lite`, `groq:qwen/qwen3.8-27b` | small and quick |
| `vision` (OCR) | `LLM_VISION_MODELS` | `gemini:gemini-3.5-flash-lite`, `gemini:gemini-3.1-flash-lite`, `gemini:gemini-3.5-flash` | Gemini only; flash-lite read a handwriting sample in about 3 s, the full models took 37–50 s |

Set at least one key. With no key for any model of a task the endpoint answers `503 "AI features are not configured on this server."`.

### Fallback and cooldown

A model is skipped to the next one on: HTTP 429, 5xx, timeout, a blocked or empty answer. A rate-limited model enters a
cooldown (the provider's `Retry-After`, otherwise 20 seconds, capped at 5 minutes) during which it is not tried. If every
model fails the caller gets `503 "The AI service is busy right now..."` with a `Retry-After` header; the frontend shows a countdown.
Cooldowns are in memory, per process. Logs record provider, model, latency and an error summary, never keys, prompts or answers.

### Free-tier facts measured on this project's keys (December 2026)

These come from probing the live APIs and can change at any time; recheck before relying on them.

- **Groq:** about 8,000 tokens per minute per model (input plus requested output). `qwen/qwen3.8-27b` additionally
  rejects requests that would exceed about 1,000 **output** tokens per minute, so the layer clamps its output to 800
  tokens per request and routes long generation elsewhere. In practice that is roughly three tutor prompts of about
  2,000 tokens per minute across the *whole organisation* before the chain falls back to Gemini. The `gpt-oss` models showed no output cap up to 6,000 tokens, only the shared budget. Prompts for Groq are trimmed to a 7,500-token budget (`fit_chunks`, `trim_text_to_tokens`).
- **Google AI Studio:** the Flash family worked on a free key (`gemini-3.5-flash`, `3.5-flash-lite`, `3.1-flash-lite`,
  `3.7-flash`, `3.8-flash`, `flash-latest`); Pro models were quota-blocked (`429`); `gemini-2.5-*` models were retired for new keys
  (`404`). `gemini-3.8-flash` returned `503 high demand` during testing, so it is not a default. Per-minute and per-day request limits are
  not exposed by the API and were **not** measured.
- Typical latencies: tutor answer about 0.4–1 s (qwen) or 2–6 s (flash-lite fallback); first tutor call after a cold start
  about 13–19 s while the embedding model loads; quiz or assignment generation 7–12 s; practice quiz about 8–13 s.

## Who may use AI, and how much

Every AI request passes `enforce_ai_access` (in `core/ai_access.py`) which checks, in order:

1. **Per-user rate limit** (in memory, per minute): `AI_CHAT_PER_MINUTE` (12), `AI_GENERATE_PER_MINUTE` (6), `AI_PRACTICE_PER_MINUTE` (6), `AI_FEEDBACK_PER_MINUTE` (10). `0` turns a limit off. Exceeding it gives `429` with `Retry-After`.
2. The caller belongs to an institution (platform admins cannot use AI).
3. **Platform switch** `institutions.ai_enabled` (set by the platform admin) and **institution switch** `ai_admin_enabled` (set by the institution admin in Settings). Either off gives `403` with a plain message.
4. **Daily quota** `institutions.ai_daily_quota` (UTC day, platform-set, `NULL` = unlimited). It counts *LLM calls* (one `ai_usage` row per successful call), not requests. Exceeding it gives `429` ("resets at 00:00 UTC").

Usage is recorded per institution and per user in `ai_usage` (task and model) and shown to admins in Settings and in
the institution insights. Background jobs use the non-raising `ai_block_reason` instead.

## The tutor (and coach)

- **Who:** students get the *tutor*; teachers and admins get the *coach* (helps prepare and explain material, cites when it uses
  the course's PDFs). A student must be enrolled; a teacher must teach the course; an admin may use any course of the institution.
- **Material:** only PDFs uploaded to the course **as course material** (up to 200). Other file types are not searchable
  (the UI marks searchable PDFs). Each PDF is chunked (1,000 characters, 150 overlap) and embedded locally with
  `sentence-transformers/all-mpnet-base-v2` (no key, no quota) into ChromaDB (`USE_PGVECTOR=false`) or pgvector (`true`).
  Indexing starts in the background after upload; if an index is missing when a question arrives it is built on demand
  (builds are serialised per file). Retrieval takes the top 5 chunks across the course's PDFs.
- **Grounding and citations:** the model is told to answer only from the retrieved passages and to mark claims with `[n]`.
  The API returns `sources` (`ref`, `upload_id`, `file_name`, `page`, `snippet`) for the markers actually used, and the UI shows chips
  and a Sources list. Markers that point at nothing are removed.
- **Status of a reply**, returned as `status`:
  - `answer`: answered, with citations when the material was used.
  - `not_in_material`: the course material does not cover the question; the reply says so and does not invent an answer.
  - `out_of_scope`: a request unrelated to the course or an attempt to change the tutor's role (system administration, roleplay);
    the reply is a polite refusal.
  The status is not stored per message. Teacher insights approximate "not in material" by messages without sources.
- **Language and scope:** replies follow the user's language (English, Urdu, Roman Urdu are explicitly supported); the tutor
  never performs account administration. History is per session; sessions belong to the user and course.
- **Voice input:** `POST /chat/transcribe/` sends audio to Groq Whisper (`GROQ_API_KEY` required); not covered by the model chains.

## Generation: always a draft until a teacher publishes

Only **teachers** can generate, for **their own courses**, from the course's PDFs:

| Endpoint | Produces |
|---|---|
| `POST /ai-assistant/generate-quiz/` | a quiz saved with `status: "draft"` (questions, marks, sources used) |
| `POST /ai-assistant/generate-assignment/` | an assignment saved as a draft with a generated question document and an answer-key file |
| `POST /ai-assistant/generate-exam/` | an exam paper and a marking key as downloadable documents (not stored as a course item) |
| `POST /ai-assistant/practice-quiz/` | see below (not a teacher-only feature) |

Draft quizzes and assignments are invisible to students **everywhere** (lists, direct access, submissions, gradebook,
analytics, notifications); direct access returns `404`. The teacher reviews the content, then `POST .../publish/` (or
`unpublish/`, refused once students have submitted). Items created by hand are published immediately.

## Practice quizzes

`POST /ai-assistant/practice-quiz/` `{course_id, num_questions (1–10), topic?}` builds an **ungraded** quiz with options,
the correct answer, a short explanation and the source page for each question, from the course's PDFs. Nothing is stored.
Enrolled students, the course's teacher and admins may call it. A course with no PDF material returns `422`.

## Plagiarism checks

Not an AI feature, but often confused with one: the **typed-document check** (assignments with *requires typed plagiarism* on)
extracts text from `.txt`, `.docx` or `.pdf` submissions and compares it with other submissions to the **same
assignment** using TF-IDF cosine similarity (unigrams and bigrams). Flag thresholds: 70 % for essays and reports, 90 % for
coding assignments (99 % marks a near-exact copy). Each submission is compared with the *other submissions that exist when
it is checked*; later submissions are compared against it when they run. A flag is a reason to read two submissions side by
side, not proof of copying. A separate **quiz collusion report** (`GET /quizzes/{id}/plagiarism-report/`, teachers and admins) compares the options selected in multiple-choice quiz submissions and lists pairs at or above a threshold (80 % by default). Neither uses an LLM.
The handwriting add-on has its own image-based comparison.

## Operating notes

- Keep both keys configured: Gemini carries long generation and is the safety net for the tutor; Groq gives the quickest tutor replies.
- To change models without a deploy, set the `LLM_*_MODELS` variables and restart the backend.
- A class of 25+ students asking questions at the same moment can exhaust Groq's free allowance; expect `503` with a retry hint, or slower Gemini fallback answers.
- Per-institution `ai_daily_quota` is the lever to keep one institution from using the whole free allowance.
- Prompts mention "university"; adjust `app/utils/ai_chat.py` if your institutions are schools and you want different wording.
