"""001 initial schema - 幂等初始迁移

Revision ID: 001_initial
Revises:
Create Date: 2026-04-03
"""
from alembic import op
import sqlalchemy as sa


revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """幂等创建所有表（已存在则跳过）"""
    inspector = sa.inspect(op.get_bind())
    existing = inspector.get_table_names()

    if "users" not in existing:
        op.create_table("users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(50), unique=True, nullable=False),
            sa.Column("password_hash", sa.String(200), nullable=False),
            sa.Column("role", sa.String(20), nullable=False, server_default="member"),
            sa.Column("display_name", sa.String(50), server_default=""),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )

    if "teams" not in existing:
        op.create_table("teams",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("description", sa.String(500), server_default=""),
            sa.Column("status", sa.String(20), server_default="active"),
            sa.Column("manager_user_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )

    if "directions" not in existing:
        op.create_table("directions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("description", sa.String(500), server_default=""),
            sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False),
            sa.Column("status", sa.String(20), server_default="active"),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )

    if "org_memberships" not in existing:
        op.create_table("org_memberships",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("org_type", sa.String(20), nullable=False),
            sa.Column("org_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(20), server_default="member"),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
        )

    if "positions" not in existing:
        op.create_table("positions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), server_default=""),
            sa.Column("focus_points", sa.Text(), server_default=""),
            sa.Column("status", sa.String(20), server_default="active"),
            sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id")),
            sa.Column("direction_id", sa.Integer(), sa.ForeignKey("directions.id")),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )

    if "candidates" not in existing:
        op.create_table("candidates",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(100), server_default="未知"),
            sa.Column("resume_file_path", sa.String(500)),
            sa.Column("resume_markdown", sa.Text()),
            sa.Column("original_filename", sa.String(300)),
            sa.Column("email_subject", sa.String(500)),
            sa.Column("email_uid", sa.String(200)),
            sa.Column("position_id", sa.Integer(), sa.ForeignKey("positions.id")),
            sa.Column("status", sa.String(20), server_default="pending"),
            sa.Column("job_match_score", sa.Integer()),
            sa.Column("job_match_reason", sa.Text()),
            sa.Column("ability_score", sa.Integer()),
            sa.Column("ability_reason", sa.Text()),
            sa.Column("school_level", sa.String(50)),
            sa.Column("candidate_priority", sa.String(50)),
            sa.Column("suggestion", sa.Text()),
            sa.Column("education_json", sa.Text()),
            sa.Column("work_experience_json", sa.Text()),
            sa.Column("interviewer_round1", sa.String(50), server_default=""),
            sa.Column("interviewer_round2", sa.String(50), server_default=""),
            sa.Column("interviewer_round3", sa.String(50), server_default=""),
            sa.Column("interview_status", sa.String(50)),
            sa.Column("interview_status_updated_at", sa.DateTime()),
            sa.Column("hr_remark", sa.Text()),
            sa.Column("expected_city", sa.String(50)),
            sa.Column("scored_at", sa.DateTime()),
            sa.Column("reviewed_at", sa.DateTime()),
            sa.Column("viewed_at", sa.DateTime()),
            sa.Column("score_version", sa.String(20)),
            sa.Column("score_feedback", sa.String(20)),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )

    if "candidate_follow_ups" not in existing:
        op.create_table("candidate_follow_ups",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("action_type", sa.String(50), nullable=False),
            sa.Column("old_value", sa.Text()),
            sa.Column("new_value", sa.Text()),
            sa.Column("created_at", sa.DateTime()),
        )

    if "position_grants" not in existing:
        op.create_table("position_grants",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("position_id", sa.Integer(), sa.ForeignKey("positions.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("level", sa.String(20), server_default="read"),
            sa.Column("granted_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
        )

    if "hr_permissions" not in existing:
        op.create_table("hr_permissions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False),
            sa.Column("granted_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
        )

    if "email_fetch_logs" not in existing:
        op.create_table("email_fetch_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email_uid", sa.String(200)),
            sa.Column("subject", sa.String(500)),
            sa.Column("fetch_time", sa.DateTime()),
            sa.Column("status", sa.String(20)),
            sa.Column("attachment_count", sa.Integer(), server_default="0"),
            sa.Column("error_message", sa.Text()),
        )

    if "notifications" not in existing:
        op.create_table("notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("content", sa.Text(), server_default=""),
            sa.Column("link", sa.String(500), server_default=""),
            sa.Column("is_read", sa.Boolean(), server_default="0"),
            sa.Column("created_at", sa.DateTime()),
        )

    if "candidate_transfers" not in existing:
        op.create_table("candidate_transfers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("candidates.id"), nullable=False),
            sa.Column("from_position_id", sa.Integer(), sa.ForeignKey("positions.id")),
            sa.Column("to_position_id", sa.Integer(), sa.ForeignKey("positions.id")),
            sa.Column("to_manager_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("to_team_id", sa.Integer(), sa.ForeignKey("teams.id")),
            sa.Column("assigned_position_id", sa.Integer(), sa.ForeignKey("positions.id")),
            sa.Column("assigned_at", sa.DateTime()),
            sa.Column("status", sa.String(20), server_default="pending"),
            sa.Column("remark", sa.Text(), server_default=""),
            sa.Column("transferred_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime()),
        )


def downgrade() -> None:
    tables = [
        "candidate_transfers", "notifications", "email_fetch_logs",
        "hr_permissions", "position_grants", "candidate_follow_ups",
        "candidates", "positions", "org_memberships", "directions",
        "teams", "users",
    ]
    inspector = sa.inspect(op.get_bind())
    existing = inspector.get_table_names()
    for t in tables:
        if t in existing:
            op.drop_table(t)
