"""Core multi-institution guarantees: every table is tenant-aware, queries and writes are scoped."""
import pytest
from sqlalchemy import select, update

from app.core.database import Base
from app.core.tenancy import (
    ALL,
    DENY,
    TenantContextError,
    scoped_to,
    set_tenant,
    tenant_tables,
    unscoped,
)
from app.models.course import Course
from app.models.room import Room
from app.models.user import User

# Tables that deliberately carry NO institution_id, with the reason. Adding a table here is a
# design decision: every other table must have the column (NOT NULL unless noted below).
GLOBAL_TABLES = {
    "institutions": "the tenants themselves",
    "platform_settings": "platform-wide key/value configuration",
}
# Tables whose institution_id is intentionally nullable.
NULLABLE_TENANT_TABLES = {
    "users": "platform administrators belong to no institution",
    "audit_logs": "platform-level actions (create/suspend/delete institution) have no institution",
}


def test_every_table_is_tenant_aware_or_explicitly_global():
    import app.models  # noqa: F401  (register all tables)

    missing = [
        t.name for t in Base.metadata.sorted_tables
        if "institution_id" not in t.c and t.name not in GLOBAL_TABLES
    ]
    assert not missing, (
        f"Tables without institution_id: {missing}. New tenant-owned tables must use TenantMixin "
        "(and an Alembic migration with backfill); truly global ones must be listed in GLOBAL_TABLES."
    )


def test_tenant_columns_are_not_null_except_documented():
    for table in Base.metadata.sorted_tables:
        if "institution_id" not in table.c:
            continue
        col = table.c.institution_id
        if table.name in NULLABLE_TENANT_TABLES:
            assert col.nullable
        else:
            assert not col.nullable, f"{table.name}.institution_id must be NOT NULL"
        fks = {fk.column.table.name for fk in col.foreign_keys}
        assert fks == {"institutions"}, f"{table.name}.institution_id must reference institutions"


def test_tenant_tables_helper_matches_metadata():
    names = set(tenant_tables())
    assert "courses" in names and "institutions" not in names and "platform_settings" not in names


def test_queries_are_scoped_to_the_session_tenant(mt):
    a, b = mt.new_institution(), mt.new_institution()
    wa, wb = mt.world(a), mt.world(b)

    db = mt.tenant_db(a)
    assert {c.name for c in db.query(Course).all()} == {f"{wa['mark']}-course"}
    assert db.query(Course).filter(Course.id == wb["course_id"]).first() is None
    assert db.get(Course, wb["course_id"]) is None
    assert {u.email for u in db.query(User).all()} == {wa["admin_email"], wa["teacher_email"], wa["student_email"]}
    db.close()

    # aggregate / count queries are scoped too
    db = mt.tenant_db(b)
    from sqlalchemy import func
    assert db.query(func.count(Course.id)).scalar() == 1
    assert db.execute(select(Room.name)).scalars().all() == [f"{wb['mark']}-room"]
    db.close()


def test_unscoped_and_deny_sessions(mt):
    a, b = mt.new_institution(), mt.new_institution()
    mt.world(a), mt.world(b)

    db = mt.Session()  # bare session = trusted/unscoped
    assert db.query(Course).count() == 2
    set_tenant(db, DENY)
    assert db.query(Course).count() == 0
    with unscoped(db):
        assert db.query(Course).count() == 2
    assert db.query(Course).count() == 0  # scope restored after the block
    set_tenant(db, ALL)
    assert db.query(Course).count() == 2
    with scoped_to(db, a):
        assert db.query(Course).count() == 1
    db.close()


def test_bulk_update_and_delete_are_scoped(mt):
    a, b = mt.new_institution(), mt.new_institution()
    wa, wb = mt.world(a), mt.world(b)

    db = mt.tenant_db(a)
    db.query(Course).update({"is_active": False})
    db.commit()
    db.execute(update(Room).values(notes="touched"))
    db.commit()
    db.close()

    check = mt.Session()
    states = {c.institution_id: c.is_active for c in check.query(Course).all()}
    assert states == {a: False, b: True}
    notes = {r.institution_id: r.notes for r in check.query(Room).all()}
    assert notes == {a: "touched", b: None}

    db = mt.tenant_db(a)
    db.query(Room).delete()
    db.commit()
    db.close()
    assert check.query(Room).count() == 1  # B's room survived A's bulk delete
    check.close()


def test_insert_is_stamped_with_the_session_tenant(mt):
    a = mt.new_institution()
    db = mt.tenant_db(a)
    room = Room(name="Stamped")
    db.add(room)
    db.commit()
    assert room.institution_id == a
    db.close()


def test_cross_tenant_write_is_refused(mt):
    a, b = mt.new_institution(), mt.new_institution()
    db = mt.tenant_db(a)
    db.add(Room(name="Smuggled", institution_id=b))
    with pytest.raises(TenantContextError):
        db.commit()
    db.rollback()
    db.close()


def test_deny_session_cannot_write_tenant_rows(mt):
    db = mt.Session()
    set_tenant(db, DENY)
    db.add(Room(name="Nope"))
    with pytest.raises(TenantContextError):
        db.commit()
    db.rollback()
    db.close()


def test_modifying_another_tenants_loaded_object_is_refused(mt):
    a, b = mt.new_institution(), mt.new_institution()
    mt.world(a), mt.world(b)
    db = mt.Session()  # unscoped load of B's room, then handed to an A-scoped session
    room = db.query(Room).filter(Room.institution_id == b).first()
    db.close()
    db = mt.tenant_db(a)
    db.add(room)
    room.name = "hijacked"
    with pytest.raises(TenantContextError):
        db.commit()
    db.rollback()
    db.close()


def test_relationship_lazy_loads_stay_inside_the_tenant(mt):
    a = mt.new_institution()
    w = mt.world(a)
    db = mt.tenant_db(a)
    course = db.query(Course).filter(Course.id == w["course_id"]).one()
    assert [s.room_number for s in course.schedules] == [f"{w['mark']}-room"]
    assert course.instructor.email == w["teacher_email"]
    db.close()


def test_rows_may_not_reference_another_institutions_parents(mt):
    """Defence in depth: even a handler that forgets to look its parent up cannot create a row
    in A that points at B's course (the flush-time foreign key check refuses it)."""
    from app.models.chat import ChatSession
    from app.models.course_upload import CourseUpload
    from app.models.media_comment import MediaComment

    a, b = mt.new_institution(), mt.new_institution()
    wa, wb = mt.world(a, "alpha"), mt.world(b, "bravo")

    db = mt.tenant_db(a)
    db.add(ChatSession(course_id=wb["course_id"], user_id=wa["student_id"], title="x"))
    with pytest.raises(TenantContextError):
        db.commit()
    db.rollback()

    db.add(MediaComment(upload_id=wb["upload_id"], author_id=wa["student_id"], content="x"))
    with pytest.raises(TenantContextError):
        db.commit()
    db.rollback()

    # referencing your own parents still works
    db.add(ChatSession(course_id=wa["course_id"], user_id=wa["student_id"], title="ok"))
    db.commit()
    db.close()
