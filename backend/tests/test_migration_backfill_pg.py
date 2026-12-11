"""Real-PostgreSQL check of the multi-institution migration (skipped unless a server is given).

    MIGRATION_TEST_ADMIN_URL=postgresql://user:pass@localhost:54329/postgres uv run pytest tests/test_migration_backfill_pg.py

It builds a throwaway database at the pre-tenancy revision, fills EVERY table with a row,
upgrades to head, and checks that every existing row was adopted by the default institution,
constraints are tight, ON DELETE CASCADE works, and downgrade/upgrade round-trips.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

ADMIN_URL = os.getenv("MIGRATION_TEST_ADMIN_URL")
pytestmark = pytest.mark.skipif(not ADMIN_URL, reason="set MIGRATION_TEST_ADMIN_URL to run the PostgreSQL migration test")

BACKEND = Path(__file__).resolve().parent.parent
OLD_REVISION = "c3d4e5f6a7b8"


def _alembic(url, *args):
    env = {**os.environ, "DATABASE_URL": url}
    out = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert out.returncode == 0, f"alembic {' '.join(args)} failed:\n{out.stdout}\n{out.stderr}"


def _dummy(col, counter, parent_ids):
    t = col.type
    if col.foreign_keys:
        fk = next(iter(col.foreign_keys))
        return parent_ids[fk.column.table.name]
    if isinstance(t, postgresql.ENUM):
        return t.enums[0]
    if isinstance(t, sa.Boolean):
        return False
    if isinstance(t, (sa.Integer,)):
        return counter
    if isinstance(t, (sa.Numeric, sa.Float)):
        return Decimal("1")
    if isinstance(t, sa.DateTime):
        return dt.datetime.now(dt.timezone.utc)
    if isinstance(t, sa.Date):
        return dt.date.today()
    if isinstance(t, (postgresql.JSON, postgresql.JSONB, sa.JSON)):
        return []
    if isinstance(t, (sa.String, sa.Text)):
        limit = getattr(t, "length", None) or 50
        return f"v{counter}"[:limit]
    raise AssertionError(f"no dummy for {col.table.name}.{col.name}: {t!r}")


def _populate(engine):
    """One valid row in every table of the pre-tenancy schema; returns {table: row count}."""
    meta = sa.MetaData()
    meta.reflect(bind=engine)
    inserted = {}
    parent_ids = {}
    n = 0
    with engine.begin() as conn:
        for table in meta.sorted_tables:
            if table.name in {"alembic_version", "langchain_pg_collection", "langchain_pg_embedding"}:
                continue
            values = {}
            n += 1
            for col in table.c:
                if col.primary_key and col.autoincrement:
                    continue
                if col.nullable or col.server_default is not None:
                    continue
                values[col.name] = _dummy(col, n, parent_ids)
            res = conn.execute(table.insert().values(**values).returning(*table.primary_key.columns))
            row = res.first()
            parent_ids[table.name] = row[0] if row is not None and len(row) == 1 else None
            inserted[table.name] = 1
    return inserted


@pytest.fixture
def pgdb():
    name = f"unilms_migtest_{uuid.uuid4().hex[:8]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    base = sa.engine.make_url(ADMIN_URL).set(database=name)
    url = base.render_as_string(hide_password=False)
    engine = sa.create_engine(url)
    try:
        yield url, engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _tenant_columns(engine):
    insp = sa.inspect(engine)
    return {t for t in insp.get_table_names() if "institution_id" in {c["name"] for c in insp.get_columns(t)}}


def test_backfill_constraints_cascade_and_roundtrip(pgdb):
    url, engine = pgdb
    _alembic(url, "upgrade", OLD_REVISION)
    before = _populate(engine)
    assert before["users"] == 1 and before["courses"] == 1 and len(before) >= 30

    _alembic(url, "upgrade", "head")
    tenant_tables = _tenant_columns(engine)
    assert {"users", "courses", "rooms", "assignments", "quiz_options", "chat_messages", "audit_logs", "quiz_clos", "assignment_clos"} <= tenant_tables
    assert "institutions" not in tenant_tables and "platform_settings" not in tenant_tables

    with engine.connect() as c:
        default = c.execute(sa.text("SELECT id, slug, name FROM institutions")).all()
        assert [(r.slug, r.name) for r in default] == [("default", "Default Institution")]
        default_id = default[0].id
        for table in sorted(tenant_tables):
            total = c.execute(sa.text(f'SELECT count(*) FROM "{table}"')).scalar()
            adopted = c.execute(sa.text(f'SELECT count(*) FROM "{table}" WHERE institution_id = :d'), {"d": default_id}).scalar()
            assert total == adopted, f"{table}: {total - adopted} rows not adopted by the default institution"
            if table in before:
                assert total == before[table], f"{table}: row count changed ({before[table]} -> {total})"
        # constraints: NOT NULL except users/audit_logs; every FK to institutions cascades
        nullable = {r.table_name: r.is_nullable for r in c.execute(sa.text(
            "SELECT table_name, is_nullable FROM information_schema.columns WHERE column_name='institution_id' AND table_schema='public'"))}
        for table in tenant_tables:
            assert nullable[table] == ("YES" if table in {"users", "audit_logs"} else "NO"), table
        fks = c.execute(sa.text(
            "SELECT conrelid::regclass::text AS tbl, confdeltype FROM pg_constraint "
            "WHERE contype='f' AND confrelid='institutions'::regclass")).all()
        assert {r.tbl for r in fks} >= tenant_tables - {"institutions"}
        assert all(r.confdeltype == "c" for r in fks), "every institution FK must be ON DELETE CASCADE"
        # per-institution uniqueness replaced the global room-name / singleton semester rules
        cons = {r.conname for r in c.execute(sa.text("SELECT conname FROM pg_constraint WHERE contype='u'"))}
        assert {"uq_room_institution_name", "uq_semester_config_institution"} <= cons
        assert "uq_rooms_name" not in cons

    # the models read the migrated data through the tenant filter
    from app.core.tenancy import set_tenant
    from app.models.course import Course
    from sqlalchemy.orm import sessionmaker

    db = sessionmaker(bind=engine)()
    set_tenant(db, default_id)
    assert db.query(Course).count() == 1
    set_tenant(db, default_id + 1)
    assert db.query(Course).count() == 0
    db.close()

    # deleting the institution removes everything it owned (database-level cascade)
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM institutions WHERE id = :d"), {"d": default_id})
    with engine.connect() as c:
        for table in sorted(tenant_tables):
            assert c.execute(sa.text(f'SELECT count(*) FROM "{table}"')).scalar() == 0, f"{table} survived the cascade"


def test_downgrade_then_upgrade_again_keeps_data(pgdb):
    url, engine = pgdb
    _alembic(url, "upgrade", OLD_REVISION)
    before = _populate(engine)
    _alembic(url, "upgrade", "head")
    _alembic(url, "downgrade", OLD_REVISION)
    insp = sa.inspect(engine)
    assert "institutions" not in insp.get_table_names()
    assert "institution_id" not in {c["name"] for c in insp.get_columns("courses")}
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM courses")).scalar() == before["courses"]
        assert c.execute(sa.text("SELECT count(*) FROM users")).scalar() == before["users"]
    _alembic(url, "upgrade", "head")
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM courses WHERE institution_id IS NOT NULL")).scalar() == before["courses"]


def test_fresh_database_upgrades_to_head(pgdb):
    url, engine = pgdb
    _alembic(url, "upgrade", "head")
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM institutions")).scalar() == 1   # the 'default' institution
        assert c.execute(sa.text("SELECT count(*) FROM users")).scalar() == 0
    # NOTE: downgrading all the way to base is not tested: the 2b97f395251b (semester config)
    # downgrade is broken independently of multi-institution support.
    _alembic(url, "downgrade", OLD_REVISION)
    assert "institutions" not in sa.inspect(engine).get_table_names()


# ── handwriting verification add-on migration (f6a7b8c9d0e1) ───────────────────

ADDON_PARENT = "e5f6a7b8c9d0"


def test_addon_migration_defaults_to_no_addons_and_round_trips(pgdb):
    url, engine = pgdb
    _alembic(url, "upgrade", ADDON_PARENT)
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO institutions (name, slug) VALUES ('Existing School', 'existing')"))

    _alembic(url, "upgrade", "head")
    insp = sa.inspect(engine)
    # every pre-existing institution starts with NO add-ons (the migration never enables anything)
    with engine.connect() as c:
        rows = c.execute(sa.text("SELECT slug, addons FROM institutions ORDER BY id")).all()
    assert {r.slug for r in rows} >= {"default", "existing"}
    assert all(list(r.addons) == [] for r in rows), rows
    col = {c["name"]: c for c in insp.get_columns("institutions")}["addons"]
    assert col["nullable"] is False

    # the restored tables are tenant-owned: institution_id NOT NULL, cascading FK, one settings row per institution
    for table in ("handwriting_baseline_samples", "writer_verification_results", "forensics_settings"):
        cols = {c["name"]: c for c in insp.get_columns(table)}
        assert cols["institution_id"]["nullable"] is False, table
    with engine.connect() as c:
        fks = {r.tbl: r.confdeltype for r in c.execute(sa.text(
            "SELECT conrelid::regclass::text AS tbl, confdeltype FROM pg_constraint WHERE contype='f' AND confrelid='institutions'::regclass"))}
        uniq = {r.conname for r in c.execute(sa.text("SELECT conname FROM pg_constraint WHERE contype='u'"))}
    for table in ("handwriting_baseline_samples", "writer_verification_results", "forensics_settings"):
        assert fks[table] == "c", table
    assert "uq_forensics_settings_institution" in uniq
    assert "requires_handwriting" in {c["name"] for c in insp.get_columns("assignments")}
    assert "preprocessing_metadata" in {c["name"] for c in insp.get_columns("assignment_submissions")}

    # deleting an institution removes its forensics settings (database cascade)
    with engine.begin() as c:
        iid = c.execute(sa.text("SELECT id FROM institutions WHERE slug='existing'")).scalar()
        c.execute(sa.text("INSERT INTO forensics_settings (institution_id) VALUES (:i)"), {"i": iid})
        dup = None
        try:
            with c.begin_nested():
                c.execute(sa.text("INSERT INTO forensics_settings (institution_id) VALUES (:i)"), {"i": iid})
        except sa.exc.IntegrityError as exc:
            dup = exc
        assert dup is not None, "a second settings row for one institution must violate the unique constraint"
        c.execute(sa.text("DELETE FROM institutions WHERE id=:i"), {"i": iid})
        assert c.execute(sa.text("SELECT count(*) FROM forensics_settings WHERE institution_id=:i"), {"i": iid}).scalar() == 0

    # down then up again: the add-on column and tables come back empty
    _alembic(url, "downgrade", ADDON_PARENT)
    insp = sa.inspect(engine)
    assert "forensics_settings" not in insp.get_table_names()
    assert "addons" not in {c["name"] for c in insp.get_columns("institutions")}
    _alembic(url, "upgrade", "head")
    insp = sa.inspect(engine)
    assert "forensics_settings" in insp.get_table_names()
    with engine.connect() as c:
        assert all(list(r.addons) == [] for r in c.execute(sa.text("SELECT addons FROM institutions")))
