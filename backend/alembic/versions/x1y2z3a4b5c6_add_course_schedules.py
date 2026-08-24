"""add per-day course_schedules table + backfill from legacy schedule fields

Revision ID: x1y2z3a4b5c6
Revises: w1x2y3z4a5b6
Create Date: 2026-07-07 00:00:00.000000
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "x1y2z3a4b5c6"
down_revision = "w1x2y3z4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_schedules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, index=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("day", sa.String(10), nullable=False),            # "Mon".."Sat"
        sa.Column("room_number", sa.String(50), nullable=True),
        sa.Column("schedule_time", sa.String(50), nullable=False),  # "HH:MM-HH:MM"
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("course_id", "day", name="uq_course_schedule_day"),
    )

    # ── Backfill: expand each course's legacy (schedule_days × schedule_time)
    # into one per-day row, carrying the single room. Idempotent: skips courses
    # that already have schedule rows.
    bind = op.get_bind()
    courses = bind.execute(
        sa.text(
            "SELECT id, room_number, schedule_days, schedule_time "
            "FROM courses "
            "WHERE schedule_days IS NOT NULL AND schedule_time IS NOT NULL"
        )
    ).fetchall()

    insert_sql = sa.text(
        "INSERT INTO course_schedules (course_id, day, room_number, schedule_time, created_at, updated_at) "
        "VALUES (:course_id, :day, :room_number, :schedule_time, now(), now())"
    )
    exists_sql = sa.text("SELECT 1 FROM course_schedules WHERE course_id = :cid LIMIT 1")

    for course_id, room_number, schedule_days, schedule_time in courses:
        if bind.execute(exists_sql, {"cid": course_id}).first():
            continue
        try:
            days = json.loads(schedule_days) if schedule_days else []
        except (ValueError, TypeError):
            days = []
        seen = set()
        for day in days:
            if not isinstance(day, str):
                continue
            day = day.strip()
            if not day or day in seen:
                continue
            seen.add(day)
            bind.execute(insert_sql, {
                "course_id": course_id,
                "day": day,
                "room_number": room_number,
                "schedule_time": schedule_time,
            })


def downgrade() -> None:
    op.drop_table("course_schedules")
