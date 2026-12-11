# Multi-institution model and isolation

One deployment hosts many institutions (tenants). This page describes how separation works as implemented, what is
automatic, what is not, and the rules for writing new code. The code is in `backend/app/core/tenancy.py`,
`path_guard.py`, `api/functions/auth.py`, `core/impersonation.py` and `models/common.py`.

## The model

- `institutions` holds name, `slug` (unique, URL-safe), logo key, time zone, contact email, `plan` label, `is_active`
  (suspension flag with a reason), `max_users`, `ai_enabled` (platform allows AI), `ai_admin_enabled` (institution admin
  switch), `ai_daily_quota`, and `addons` (a JSON list of enabled add-on keys).
- `users.institution_id` points at the institution. It is `NULL` only for **platform admins** (`users.is_platform_admin`).
  Email addresses are unique across the whole platform: one account belongs to one institution.
- Roles inside an institution are `Student`, `Faculty` (shown as Teacher) and `Admin` (institution admin).
- `platform_settings` is a key/value table for platform-wide switches (currently `signup_enabled`).

Every other table (38 of the 40, see [data-model.md](data-model.md)) is tenant-owned: it has a NOT NULL `institution_id`
that references `institutions` with `ON DELETE CASCADE`. Two exceptions are documented in the test suite: `users`
(nullable for platform admins) and `audit_logs` (nullable for platform-level actions). The only tables without the column
are `institutions` and `platform_settings`. Deleting an institution therefore cascades through all of its data.

## How isolation is enforced

Isolation does not depend on each route remembering to filter. Four mechanisms apply to every request:

1. **Automatic query scoping.** `do_orm_execute` adds `institution_id == <tenant>` to every ORM `SELECT`,
   relationship load, join and ORM-enabled `UPDATE`/`DELETE` on any model that derives from `TenantScoped`
   (the `TenantMixin`). A forgotten `.filter(...)` therefore returns nothing from another institution.
2. **Automatic stamping and write guard.** `before_flush` sets `institution_id` on new rows from the session's tenant, and
   raises `TenantContextError` when a row would be created, changed or deleted in a different institution than the session's.
   It also checks that a new row's foreign keys point at parents of the *same* institution (so a payload cannot say
   `room_id: <another institution's room>`).
3. **Fail-closed sessions.** The request session from `get_db` starts in the `DENY` state (scope `-1`, matches no
   rows, writes to tenant tables are refused). Authentication (`authenticate_token`) switches it to the caller's institution.
   Only trusted code lifts the scope explicitly with `unscoped(db)` (login lookup by email, the platform console,
   token validation). A plain `SessionLocal()` outside a request (scripts, seeders, tests) is unscoped.
4. **Path guard.** The router-level dependency `tenant_path_guard` checks every resource id in the URL through the
   caller's scoped session (`course_id`, `upload_id`, `assignment_id`, `quiz_id`, `submission_id`, `user_id`, `session_id`,
   `announcement_id`, `room_id`, `sample_id`, ...). If the row is not visible, the answer is `404 "<Thing> not found"`,
   identical to a row that does not exist, before the handler runs. It covers HTTP and the WebSocket route.

`TenantContextError` that escapes a handler is turned into the same `404` by an exception handler in `main.py`.

### Authentication and scope

`authenticate_token(token, db, mode)` decides the scope:

| Caller | `mode="tenant"` (normal routes) | `mode="any"` (`/users/me`, `/auth/me`, change password) | `mode="platform"` |
|---|---|---|---|
| Institution member | scoped to their institution | same | `403` |
| Platform admin | `403` ("must enter an institution") | allowed, tenant data denied | allowed, unscoped |
| Support token (`impersonator_id`) | scoped to the entered institution, acts as that institution's admin | same | `403` |

Checks always applied: the user must exist and be active; the token's `institution_id` must equal the database row's;
a non-platform user's institution must be active (suspended institutions get `403` with a clear message on login and on
live tokens). Support tokens additionally require the named platform admin to still be an active platform admin.

### Platform admin and "enter institution"

`POST /platform/institutions/{id}/enter` returns a 60-minute token that acts as an admin of that institution (it requires
an active admin to exist, otherwise `409`). Platform admins may enter *suspended* institutions (for support and export).
The `ImpersonationAuditMiddleware` tags every request made with such a token; each write (non-`GET`) produces a
`PLATFORM_ACTION` audit row in the institution's log with the platform admin's id, and audit rows written during the session
carry `impersonated_by`. The frontend shows a persistent support-mode banner with an exit button.

### Storage, files and indexes

- New uploads use keys `i<institution_id>/...`; `delete_prefix` removes an institution's files when it is deleted.
  Keys without the prefix (older data) remain valid. `/api/files/{path}` needs a token and verifies ownership.
- Tutor indexes are per upload (`file_<upload_id>`); retrieval always starts from a course obtained through the scoped
  session, and deleting an institution deletes its vector collections.
- AI usage (`ai_usage`) is recorded per institution and per user; quotas and switches are per institution ([ai.md](ai.md)).

## What is *not* automatic

- **Hand-written SQL.** `db.execute(text(...))`, Core `select(Table)`, bulk statements built from `Table` objects and
  raw connections bypass the ORM hook. The two places that need them (the learning-objective link tables
  `quiz_clos` / `assignment_clos`, and a dependency count when deleting a user) are handled explicitly. Treat any new
  use as a review item: filter by `institution_id` yourself and add a cross-institution test.
- **Background jobs.** They create their own session. Use `tenant_session(institution_id)` or `scoped_to(db, id)`
  with the institution of the object being processed; never process with an unscoped session.
- **In-process caches and registries** keyed by plain ids (rate limiters, WebSocket rooms, task manager) are per process and not
  tenant-aware; their keys must include enough to avoid collisions across institutions (course and user ids are globally unique,
  so today they cannot collide).
- **Email uniqueness is global.** An admin who creates a member whose email already exists in another institution gets `409`.
  That reveals that the address is in use on the platform.
- `GET /public/institutions/{slug}` lets anyone check whether a slug exists (it returns only name and logo, and `404` for
  unknown or suspended institutions; it is rate-limited).

## Rules for contributors

1. New tenant-owned table: derive from `TenantMixin` (put it **first** in the bases) and write an Alembic migration that adds
   the column NOT NULL with an index and a cascading foreign key, backfilling existing rows. Only truly platform-global tables
   may skip it, and they must be added to `GLOBAL_TABLES` in `tests/test_tenancy_core.py` with a reason.
2. Never pass `institution_id` from client input. It comes from the session.
3. New route with a resource id in the path: name the path parameter like the existing ones so the guard covers it
   (`course_id`, `assignment_id`, ...). A new kind of id needs an entry in `path_guard._resources()` and `_LABELS`.
4. Unknown or foreign ids answer `404`, never `403`, so existence is not revealed.
5. Write the cross-institution test: create two institutions, have A try to read, change, delete and reference B's object
   (including inside A's own payloads). The `mt` fixture in `tests/conftest.py`, `tests/insight_fixtures.py` and
   `tests/test_tenant_isolation_api.py` show how.
6. Add the new routes to `backend/scripts/e2e_tenant_attack.py` for the real-HTTP run.

## How it is tested

| Check | Where | What it proves |
|---|---|---|
| Table coverage | `tests/test_tenancy_core.py` | every table has `institution_id` (NOT NULL unless listed) and an FK to `institutions`, or is listed as global |
| Scoping, stamping, write and FK guards | `tests/test_tenancy_core.py`, `test_tenancy_extras.py` | the ORM hooks behave as described, sessions fail closed |
| Cross-institution API tests | `tests/test_tenant_isolation_api.py` and the per-feature suites | reads, writes, deletes and cross-references are refused for every resource family, per role |
| Platform console | `tests/test_platform_console.py` | create/suspend/reactivate/delete/enter, signup switch, audit trail, platform-only reach |
| Migration backfill (real Postgres) | `tests/test_migration_backfill_pg.py` (needs `MIGRATION_TEST_ADMIN_URL`) | a database at the pre-tenancy revision with rows in every table upgrades with everything moved into the default institution |
| Attack run over real HTTP | `backend/scripts/e2e_tenant_attack.py` | two institutions on a real server and database; prints PASS/FAIL per attempted breach |

Run the attack script against a throwaway database only: it creates institutions named `e2e-alpha` / `e2e-bravo`.
