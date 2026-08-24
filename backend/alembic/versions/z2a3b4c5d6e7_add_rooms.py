"""add rooms registry + course_schedules.room_id

Creates the admin-managed rooms table, links course_schedules to it via a
nullable room_id FK (SET NULL on room deletion), and backfills:
every distinct room string already used by schedules/courses becomes a
registry room, and existing schedule rows are linked by case-insensitive
name match. room_number stays as the denormalized mirror of Room.name.

Revision ID: z2a3b4c5d6e7
Revises: x1y2z3a4b5c6
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "z2a3b4c5d6e7"
down_revision = "x1y2z3a4b5c6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, index=True),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("building", sa.String(length=100), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("room_type", sa.String(length=30), nullable=False, server_default="classroom"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_unique_constraint("uq_rooms_name", "rooms", ["name"])
    op.create_index("ix_rooms_name", "rooms", ["name"])

    op.add_column("course_schedules", sa.Column("room_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_course_schedules_room_id",
        "course_schedules",
        "rooms",
        ["room_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_course_schedules_room_id", "course_schedules", ["room_id"])

    # Backfill the registry from every room string already in use
    # (per-day schedule rows + legacy course column), deduped case-insensitively.
    op.execute(
        """
        INSERT INTO rooms (name, room_type, is_active, created_at, updated_at)
        SELECT DISTINCT ON (lower(trim(src.rn))) trim(src.rn), 'classroom', true, now(), now()
        FROM (
            SELECT room_number AS rn FROM course_schedules
            WHERE room_number IS NOT NULL AND trim(room_number) <> ''
            UNION ALL
            SELECT room_number FROM courses
            WHERE room_number IS NOT NULL AND trim(room_number) <> ''
        ) src
        WHERE NOT EXISTS (
            SELECT 1 FROM rooms r WHERE lower(r.name) = lower(trim(src.rn))
        )
        ORDER BY lower(trim(src.rn))
        """
    )

    # Link existing schedule rows to their registry room by name.
    op.execute(
        """
        UPDATE course_schedules cs
        SET room_id = r.id
        FROM rooms r
        WHERE cs.room_id IS NULL
          AND cs.room_number IS NOT NULL
          AND lower(trim(cs.room_number)) = lower(r.name)
        """
    )


def downgrade() -> None:
    op.drop_index("ix_course_schedules_room_id", table_name="course_schedules")
    op.drop_constraint("fk_course_schedules_room_id", "course_schedules", type_="foreignkey")
    op.drop_column("course_schedules", "room_id")
    op.drop_index("ix_rooms_name", table_name="rooms")
    op.drop_constraint("uq_rooms_name", "rooms", type_="unique")
    op.drop_table("rooms")
