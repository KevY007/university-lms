"""Generate docs/api.md and docs/data-model.md from the running application code.

    cd backend
    uv run python scripts/gen_api_docs.py            # write both files
    uv run python scripts/gen_api_docs.py --check    # exit 1 if either file is out of date

The output is deterministic (sorted by route order / table name) so tests/test_docs_in_sync.py can
compare it with the committed files. Nothing here talks to a database: it only inspects the FastAPI
route table, the generated OpenAPI document and the SQLAlchemy metadata.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
DOCS_DIR = BACKEND_DIR.parent / "docs"
API_DOC = DOCS_DIR / "api.md"
MODEL_DOC = DOCS_DIR / "data-model.md"


def load_app():
    """Import the FastAPI app. A throwaway SQLite URL is used when no DATABASE_URL is configured, so
    generating docs never needs the real database (the import-time seeders fail quietly and are
    irrelevant here)."""
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    os.environ.setdefault("SECRET_KEY", "docs")
    os.environ.setdefault("REFRESH_SECRET_KEY", "docs")
    sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app  # noqa: WPS433 (import after env setup on purpose)

    return app


# ── API ───────────────────────────────────────────────────────────────────────

_AUTH_DEPS = {"get_current_user", "get_current_user_any", "get_platform_admin"}


def _walk(dependant, found: list) -> None:
    from app.core.rolechecker import RoleChecker

    for sub in dependant.dependencies:
        call = sub.call
        if isinstance(call, RoleChecker):
            roles = "/".join(str(getattr(r, "value", r)) for r in call.allowed_roles)
            found.append(("role", roles))
        else:
            name = getattr(call, "__name__", "")
            qual = getattr(call, "__qualname__", "")
            if qual.startswith("require_addon"):
                cells = [c.cell_contents for c in (call.__closure__ or []) if isinstance(c.cell_contents, str)]
                found.append(("addon", cells[0] if cells else "?"))
            elif name in _AUTH_DEPS:
                found.append(("auth", name))
        _walk(sub, found)


def _access(route, query_params: List[str]) -> str:
    found: list = []
    _walk(route.dependant, found)
    auths = [v for k, v in found if k == "auth"]
    roles = list(dict.fromkeys(v for k, v in found if k == "role"))
    addons = list(dict.fromkeys(v for k, v in found if k == "addon"))
    if "get_platform_admin" in auths:
        base = "Platform admin"
    elif "get_current_user_any" in auths:
        base = "Any signed-in user (platform admins included)"
    elif "get_current_user" in auths:
        base = "Institution member"
        if roles:
            base += " with role " + " or ".join(roles)
    elif "token" in query_params:
        base = "Signed-in user (token in `?token=`)"
    else:
        base = "Public"
    if addons:
        base += "; add-on `" + "`, `".join(addons) + "` must be enabled"
    return base


def _schema_name(schema: Optional[dict]) -> str:
    if not schema:
        return ""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        return "fields" if name.startswith("Body_") else name  # FastAPI's auto-named form models
    if schema.get("type") == "array":
        inner = _schema_name(schema.get("items"))
        return f"list[{inner}]" if inner else "list"
    if schema.get("anyOf"):
        names = [_schema_name(s) for s in schema["anyOf"] if s.get("type") != "null"]
        return " | ".join(n for n in names if n)
    return schema.get("type", "") or ""


def _body_name(op: dict) -> str:
    body = op.get("requestBody")
    if not body:
        return ""
    content = body.get("content", {})
    for kind in ("application/json", "multipart/form-data", "application/x-www-form-urlencoded"):
        if kind in content:
            label = _schema_name(content[kind].get("schema"))
            short = {"application/json": "", "multipart/form-data": "form-data ", "application/x-www-form-urlencoded": "form "}[kind]
            return (short + label).strip()
    return ""


def _response_name(op: dict) -> str:
    for code in ("200", "201"):
        resp = op.get("responses", {}).get(code)
        if resp:
            content = resp.get("content", {})
            if "application/json" in content:
                return _schema_name(content["application/json"].get("schema"))
    return ""


def _cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_api_markdown(app) -> str:
    from fastapi.routing import APIRoute, APIWebSocketRoute

    spec = app.openapi()
    sections: Dict[str, List[str]] = {}
    order: List[str] = []
    count = 0
    ws_rows: List[str] = []

    for route in app.routes:
        if isinstance(route, APIWebSocketRoute):
            ws_rows.append(f"| `WS` | `{route.path}` | Real-time course chatroom (messages, typing, pins, polls, announcements) | Signed-in user (token in `?token=`); course members only |")
            continue
        if not isinstance(route, APIRoute):
            continue
        path_item = spec["paths"].get(route.path_format, {})
        for method in sorted(route.methods):
            op = path_item.get(method.lower())
            if not op:
                continue
            tag = (op.get("tags") or ["untagged"])[0]
            if tag not in sections:
                sections[tag] = []
                order.append(tag)
            query = [p for p in op.get("parameters", []) if p.get("in") == "query"]
            qnames = [p["name"] for p in query]
            qtxt = ", ".join(f"`{p['name']}{'*' if p.get('required') else ''}`" for p in query)
            summary = op.get("summary") or route.name.replace("_", " ").capitalize()
            sections[tag].append(
                "| `{m}` | `{p}` | {s} | {a} | {q} | {b} | {r} |".format(
                    m=method,
                    p=route.path_format,
                    s=_cell(summary),
                    a=_cell(_access(route, qnames)),
                    q=_cell(qtxt),
                    b=_cell(_body_name(op)),
                    r=_cell(_response_name(op)),
                )
            )
            count += 1

    lines = [
        "# API reference",
        "",
        "<!-- Generated by backend/scripts/gen_api_docs.py. Do not edit by hand; run the script. -->",
        "",
        f"{count} HTTP endpoints and {len(ws_rows)} WebSocket endpoint, generated from the FastAPI route table.",
        "The interactive version (with full request and response schemas) is served by the backend at `/docs`.",
        "",
        "How to read the tables:",
        "",
        "- **Access** is the dependency-level guard (who may call the route at all). Per-resource rules (your own course, "
        "your own submission, drafts hidden from students) are enforced inside the handlers; see "
        "[roles-and-permissions.md](roles-and-permissions.md).",
        "- Every route that takes a resource id in its path is first checked by the tenant path guard, so an id that "
        "belongs to another institution answers `404` (see [multi-tenancy.md](multi-tenancy.md)).",
        "- Query parameters marked `*` are required. `Body` is the request model (`form-data` / `form` for non-JSON bodies). "
        "`Response` is the success model.",
        "- Errors use the shape `{\"detail\": \"...\"}`.",
        "",
    ]
    for tag in order:
        lines += [f"## {tag}", "", "| Method | Path | Summary | Access | Query | Body | Response |", "|---|---|---|---|---|---|---|"]
        lines += sections[tag]
        lines.append("")
    if ws_rows:
        lines += ["## WebSocket", "", "| Method | Path | Purpose | Access |", "|---|---|---|---|"]
        lines += ws_rows
        lines.append("")
    return "\n".join(lines)


# ── Data model ────────────────────────────────────────────────────────────────

AREAS: Dict[str, List[str]] = {
    "Platform and institutions": ["institutions", "platform_settings", "user_invites", "ai_usage"],
    "Users and enrolment": ["users", "registered_courses", "semester_config"],
    "Courses and timetable": ["courses", "course_schedules", "rooms", "course_objectives", "quiz_clos", "assignment_clos", "weekly_roadmaps"],
    "Content": ["course_uploads", "media_comments", "media_comment_likes", "media_comment_reports", "announcements"],
    "Assessment": ["assignments", "assignment_submissions", "plagiarism_checks", "quizzes", "quiz_questions", "quiz_options", "quiz_submissions", "quiz_submission_answers"],
    "AI tutor": ["chat_sessions", "chat_messages"],
    "Course chatroom": ["chatroom_messages", "chatroom_polls", "chatroom_poll_votes"],
    "Feedback and reviews": ["teacher_reviews", "review_disputes", "lecture_feedbacks", "weekly_course_feedbacks"],
    "Handwriting verification (add-on)": ["handwriting_baseline_samples", "writer_verification_results", "forensics_settings"],
    "Audit": ["audit_logs"],
}


def _column_line(col) -> str:
    bits = [col.name]
    marks = []
    if col.primary_key:
        marks.append("pk")
    for fk in col.foreign_keys:
        marks.append(f"→ {fk.column.table.name}")
    if col.unique:
        marks.append("unique")
    if marks:
        bits.append("(" + ", ".join(marks) + ")")
    return " ".join(bits)


def render_data_model_markdown() -> str:
    # importing the app registers every model on Base.metadata
    from app.core.database import Base

    tables = Base.metadata.tables
    assigned = {t for names in AREAS.values() for t in names}
    other = sorted(t for t in tables if t not in assigned)
    groups = dict(AREAS)
    if other:
        groups["Other"] = other

    lines = [
        "# Data model",
        "",
        "<!-- Generated by backend/scripts/gen_api_docs.py from the SQLAlchemy metadata. Do not edit by hand. -->",
        "",
        f"{len(tables)} tables. **Tenant** is `yes` when the table carries `institution_id` and is therefore scoped to one "
        "institution automatically (see [multi-tenancy.md](multi-tenancy.md)); `nullable` means platform-level rows "
        "(platform admins, platform audit entries) have no institution. Timestamp columns `created_at` / `updated_at` "
        "are omitted for brevity. `→ x` marks a foreign key to table `x`.",
        "",
    ]
    for area, names in groups.items():
        present = [n for n in names if n in tables]
        if not present:
            continue
        lines += [f"## {area}", "", "| Table | Tenant | Columns |", "|---|---|---|"]
        for name in present:
            table = tables[name]
            if "institution_id" in table.c:
                tenant = "nullable" if table.c.institution_id.nullable else "yes"
            else:
                tenant = "no"
            cols = [
                _column_line(c)
                for c in table.columns
                if c.name not in {"created_at", "updated_at", "institution_id"}
            ]
            lines.append(f"| `{name}` | {tenant} | " + _cell("; ".join(cols)) + " |")
        lines.append("")
    # association tables without an ORM class are listed in AREAS already (quiz_clos, assignment_clos)
    return "\n".join(lines)


# ── CLI ───────────────────────────────────────────────────────────────────────

def render_all(app) -> Dict[Path, str]:
    return {API_DOC: render_api_markdown(app), MODEL_DOC: render_data_model_markdown()}


def main(argv: List[str]) -> int:
    app = load_app()
    outputs = render_all(app)
    if "--check" in argv:
        stale = [p for p, text in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("Out of date: " + ", ".join(str(p.relative_to(BACKEND_DIR.parent)) for p in stale))
            print("Run: cd backend && uv run python scripts/gen_api_docs.py")
            return 1
        print("docs/api.md and docs/data-model.md are up to date")
        return 0
    DOCS_DIR.mkdir(exist_ok=True)
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(BACKEND_DIR.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
