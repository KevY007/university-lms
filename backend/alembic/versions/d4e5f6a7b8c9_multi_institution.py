"""multi-institution (tenancy): institutions, per-row institution_id, admin controls

Creates ``institutions``, ``platform_settings``, ``user_invites`` and ``ai_usage``; adds
``institution_id`` to every tenant-owned table; backfills ALL existing rows into a single
'default' institution; then tightens NOT NULL, indexes and foreign keys (ON DELETE CASCADE,
so deleting an institution removes everything it owns).

Also: per-institution room names and one semester_config row per institution, new user
columns (is_platform_admin, must_change_password, password_changed_at, last_login_at) and a
wider users.email.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None

# (table, nullable_after_migration)
TENANT_TABLES = [
    ("users", True),               # platform admins have no institution
    ("rooms", False),
    ("semester_config", False),
    ("courses", False),
    ("course_schedules", False),
    ("registered_courses", False),
    ("course_uploads", False),
    ("assignments", False),
    ("assignment_submissions", False),
    ("plagiarism_checks", False),
    ("quizzes", False),
    ("quiz_questions", False),
    ("quiz_options", False),
    ("quiz_submissions", False),
    ("quiz_submission_answers", False),
    ("quiz_clos", False),
    ("assignment_clos", False),
    ("chat_sessions", False),
    ("chat_messages", False),
    ("chatroom_messages", False),
    ("chatroom_polls", False),
    ("chatroom_poll_votes", False),
    ("announcements", False),
    ("audit_logs", True),          # platform-level actions have no institution
    ("weekly_roadmaps", False),
    ("course_objectives", False),
    ("media_comments", False),
    ("media_comment_likes", False),
    ("media_comment_reports", False),
    ("teacher_reviews", False),
    ("review_disputes", False),
    ("lecture_feedbacks", False),
    ("weekly_course_feedbacks", False),
]


def _existing_tables(bind):
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()

    # ── global tables ────────────────────────────────────────────────────────
    op.create_table(
        "institutions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("logo_key", sa.String(500), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("contact_email", sa.String(255), nullable=True),
        sa.Column("plan", sa.String(30), nullable=False, server_default="free"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("suspended_reason", sa.Text(), nullable=True),
        sa.Column("max_users", sa.Integer(), nullable=True),
        sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("ai_admin_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("ai_daily_quota", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_institutions_id", "institutions", ["id"])
    op.create_index("ix_institutions_slug", "institutions", ["slug"], unique=True)

    op.create_table(
        "platform_settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # The institution that adopts every pre-existing row.
    default_id = bind.execute(
        sa.text(
            "INSERT INTO institutions (name, slug) VALUES ('Default Institution', 'default') RETURNING id"
        )
    ).scalar_one()

    # ── new user columns, wider email ────────────────────────────────────────
    op.add_column("users", sa.Column("is_platform_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("users", "email", existing_type=sa.String(50), type_=sa.String(255), existing_nullable=True)

    # ── tenant column on every tenant-owned table ────────────────────────────
    tables = _existing_tables(bind)
    for table, nullable_after in TENANT_TABLES:
        if table not in tables:
            continue
        op.add_column(table, sa.Column("institution_id", sa.Integer(), nullable=True))
        op.execute(sa.text(f"UPDATE {table} SET institution_id = :d").bindparams(d=default_id))
        if not nullable_after:
            op.alter_column(table, "institution_id", existing_type=sa.Integer(), nullable=False)
        op.create_foreign_key(
            f"fk_{table}_institution", table, "institutions", ["institution_id"], ["id"], ondelete="CASCADE"
        )
        op.create_index(f"ix_{table}_institution_id", table, ["institution_id"])

    # ── per-institution uniqueness ───────────────────────────────────────────
    # rooms.name was globally unique (unique index ix_rooms_name); make it per institution.
    inspector = sa.inspect(bind)
    # Unique constraints come first: PostgreSQL reports a constraint's backing index as an
    # index too (flagged ``duplicates_constraint``) and refuses DROP INDEX on it.
    for uc in inspector.get_unique_constraints("rooms"):
        if uc["column_names"] == ["name"]:
            op.drop_constraint(uc["name"], "rooms", type_="unique")
    for idx in sa.inspect(bind).get_indexes("rooms"):
        if idx.get("unique") and idx["column_names"] == ["name"] and not idx.get("duplicates_constraint"):
            op.drop_index(idx["name"], table_name="rooms")
    op.create_index("ix_rooms_name", "rooms", ["name"], if_not_exists=True)
    op.create_unique_constraint("uq_room_institution_name", "rooms", ["institution_id", "name"])
    op.create_unique_constraint("uq_semester_config_institution", "semester_config", ["institution_id"])

    # ── invites and AI usage (tenant-owned, new) ─────────────────────────────
    op.create_table(
        "user_invites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.Integer(), sa.ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="Student"),
        sa.Column("first_name", sa.String(50), nullable=True),
        sa.Column("last_name", sa.String(50), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_user_invites_id", "user_invites", ["id"])
    op.create_index("ix_user_invites_institution_id", "user_invites", ["institution_id"])
    op.create_index("ix_user_invites_email", "user_invites", ["email"])
    op.create_index("ix_user_invites_token_hash", "user_invites", ["token_hash"], unique=True)

    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("institution_id", sa.Integer(), sa.ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task", sa.String(30), nullable=False),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ai_usage_id", "ai_usage", ["id"])
    op.create_index("ix_ai_usage_institution_id", "ai_usage", ["institution_id"])
    op.create_index("ix_ai_usage_created_at", "ai_usage", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()

    op.drop_table("ai_usage")
    op.drop_table("user_invites")

    op.drop_constraint("uq_semester_config_institution", "semester_config", type_="unique")
    op.drop_constraint("uq_room_institution_name", "rooms", type_="unique")
    # Restore the original global uniqueness (constraint uq_rooms_name; ix_rooms_name stays a plain
    # index, exactly as the rooms migration created them). NOTE: if two institutions use the same
    # room name this fails; rename the duplicates before downgrading.
    op.create_unique_constraint("uq_rooms_name", "rooms", ["name"])

    tables = _existing_tables(bind)
    for table, _ in reversed(TENANT_TABLES):
        if table not in tables:
            continue
        op.drop_index(f"ix_{table}_institution_id", table_name=table)
        op.drop_constraint(f"fk_{table}_institution", table, type_="foreignkey")
        op.drop_column(table, "institution_id")

    op.drop_column("users", "last_login_at")
    op.drop_column("users", "password_changed_at")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "is_platform_admin")
    # users.email stays varchar(255): shrinking could truncate data and nothing depends on 50.

    op.drop_table("platform_settings")
    op.drop_index("ix_institutions_slug", table_name="institutions")
    op.drop_index("ix_institutions_id", table_name="institutions")
    op.drop_table("institutions")
