"""insights support: notification read marker, course meeting links, query indexes

* ``users.notifications_seen_at``: when the user last opened their notifications.
* ``courses.meeting_url``: optional https link to the online class (Jitsi / Meet / Zoom ...).
* Indexes for the analytics and notification queries (all ``IF NOT EXISTS``).
* PostgreSQL: advance every ``id`` sequence that is behind ``MAX(id)``. Rows written with explicit ids
  (e.g. the original ``semester_config`` row, id=1) never advanced their sequence, so the first row created
  the normal way collided with it (500 on a new institution's first settings read).

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_audit_logs_inst_created", "audit_logs", ["institution_id", "created_at"]),
    ("ix_assignments_course_id", "assignments", ["course_id"]),
    ("ix_assignment_submissions_assignment_id", "assignment_submissions", ["assignment_id"]),
    ("ix_assignment_submissions_student_id", "assignment_submissions", ["student_id"]),
    ("ix_quizzes_course_id", "quizzes", ["course_id"]),
    ("ix_quiz_submissions_student_id", "quiz_submissions", ["student_id"]),
    ("ix_chat_sessions_course_id", "chat_sessions", ["course_id"]),
    ("ix_chat_messages_session_id", "chat_messages", ["session_id"]),
    ("ix_registered_courses_course_id", "registered_courses", ["course_id"]),
]


def _resync_id_sequences() -> None:
    """Advance (never rewind) each ``id`` sequence to at least MAX(id) + 1. PostgreSQL only."""
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    rows = bind.execute(
        sa.text(
            """
            SELECT t.table_name, pg_get_serial_sequence(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name), 'id')
            FROM information_schema.tables t
            WHERE t.table_schema = current_schema() AND t.table_type = 'BASE TABLE'
              AND EXISTS (SELECT 1 FROM information_schema.columns c
                          WHERE c.table_schema = t.table_schema AND c.table_name = t.table_name AND c.column_name = 'id')
            """
        )
    ).fetchall()
    for table, seq in rows:
        if not seq:
            continue
        max_id = bind.execute(sa.text(f'SELECT COALESCE(MAX(id), 0) FROM "{table}"')).scalar() or 0
        last, is_called = bind.execute(sa.text(f"SELECT last_value, is_called FROM {seq}")).one()
        next_free = last + 1 if is_called else last
        target = max(max_id + 1, next_free)
        if target != next_free:
            bind.execute(sa.text("SELECT setval(CAST(:seq AS regclass), :value, false)"), {"seq": seq, "value": target})


def upgrade() -> None:
    op.add_column("users", sa.Column("notifications_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("courses", sa.Column("meeting_url", sa.String(length=500), nullable=True))
    for name, table, cols in INDEXES:
        op.create_index(name, table, cols, if_not_exists=True)
    _resync_id_sequences()


def downgrade() -> None:
    for name, table, _cols in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
    op.drop_column("courses", "meeting_url")
    op.drop_column("users", "notifications_seen_at")
