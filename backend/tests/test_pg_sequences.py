"""PostgreSQL regression: id sequences must be ahead of MAX(id) after the migrations.

The original ``semester_config`` row was written with id=1, which never advanced its sequence, so the
first row created the normal way for a NEW institution collided with it and the first settings read
returned 500. Skipped unless ``MIGRATION_TEST_ADMIN_URL`` points at a PostgreSQL server.
"""
import os
import uuid

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from tests.test_migration_backfill_pg import ADMIN_URL, OLD_REVISION, _alembic

pytestmark = pytest.mark.skipif(not ADMIN_URL, reason="set MIGRATION_TEST_ADMIN_URL to run the PostgreSQL tests")


@pytest.fixture
def pg():
    name = f"unilms_seqtest_{uuid.uuid4().hex[:8]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    url = sa.engine.make_url(ADMIN_URL).set(database=name).render_as_string(hide_password=False)
    engine = sa.create_engine(url)
    try:
        yield url, engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _sequences_behind(engine):
    """Tables whose ``id`` sequence would hand out an id that already exists."""
    behind = []
    with engine.connect() as c:
        tables = c.execute(sa.text(
            "SELECT t.table_name FROM information_schema.tables t WHERE t.table_schema='public' AND t.table_type='BASE TABLE' "
            "AND EXISTS (SELECT 1 FROM information_schema.columns c WHERE c.table_schema='public' AND c.table_name=t.table_name AND c.column_name='id')")).scalars().all()
        for t in tables:
            seq = c.execute(sa.text("SELECT pg_get_serial_sequence(quote_ident(:t), 'id')"), {"t": t}).scalar()
            if not seq:
                continue
            max_id = c.execute(sa.text(f'SELECT COALESCE(MAX(id), 0) FROM "{t}"')).scalar()
            last, is_called = c.execute(sa.text(f"SELECT last_value, is_called FROM {seq}")).one()
            if (last + 1 if is_called else last) <= max_id:
                behind.append(t)
    return behind


def test_sequences_are_resynced_and_new_institution_settings_work(pg, monkeypatch):
    url, engine = pg
    _alembic(url, "upgrade", OLD_REVISION)
    with engine.begin() as c:                                    # the legacy singleton, written with an explicit id
        c.execute(sa.text("INSERT INTO semester_config (id, current_semester, current_year, is_self_registration_open) VALUES (1, 'Fall', 2026, true)"))
    _alembic(url, "upgrade", "d4e5f6a7b8c9")                    # before the fix: the sequence is behind
    assert "semester_config" in _sequences_behind(engine), "control: the bug should exist before the resync migration"
    _alembic(url, "upgrade", "head")
    assert _sequences_behind(engine) == []

    # real HTTP against this database: a brand-new institution reads its settings
    import app.core.database as database_module
    from app.core.dependencies import get_db
    from app.core.tenancy import deny_all
    from app.main import app

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(database_module, "SessionLocal", Session)
    monkeypatch.setenv("IP_LIMITS_DISABLED", "1")

    def override_get_db():
        db = Session()
        deny_all(db)
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        r = client.post("/auth/register-institution", json={
            "institution_name": "Sequence School", "admin_email": "seq-admin@ins.test", "admin_password": "Sequence123!",
        })
        assert r.status_code == 201, r.text
        head = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert client.get("/institution/settings", headers=head).status_code == 200
        sem = client.get("/courses/semester/current/", headers=head)
        assert sem.status_code == 200, sem.text
        # a second institution too (the collision used to hit the first one created after migration)
        r2 = client.post("/auth/register-institution", json={
            "institution_name": "Second School", "admin_email": "seq-admin2@ins.test", "admin_password": "Sequence123!",
        })
        assert r2.status_code == 201
        head2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}
        assert client.get("/courses/semester/current/", headers=head2).status_code == 200
        me = client.get("/users/me/", headers=head).json()
        assert me["last_login_at"] is not None                   # signup stamps the login
    finally:
        app.dependency_overrides.clear()
    assert _sequences_behind(engine) == []


def test_resync_never_rewinds_a_sequence(pg):
    url, engine = pg
    _alembic(url, "upgrade", "d4e5f6a7b8c9")
    with engine.begin() as c:
        c.execute(sa.text("SELECT setval(pg_get_serial_sequence('rooms', 'id'), 500)"))   # ids were handed out and rows later deleted
    _alembic(url, "upgrade", "head")
    with engine.connect() as c:
        last = c.execute(sa.text("SELECT last_value FROM rooms_id_seq")).scalar()
    assert last == 500
