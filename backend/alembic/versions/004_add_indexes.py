"""添加关键查询索引

Revision ID: 004_add_indexes
Revises: 003_hr_role
"""

from alembic import op

revision = "004_add_indexes"
down_revision = "003_hr_role"


def upgrade():
    # ── candidates 表（数据量最大、查询最频繁） ──
    op.create_index("ix_candidates_position_id", "candidates", ["position_id"])
    op.create_index("ix_candidates_status", "candidates", ["status"])
    op.create_index("ix_candidates_position_status", "candidates", ["position_id", "status"])
    op.create_index("ix_candidates_created_at", "candidates", ["created_at"])
    op.create_index("ix_candidates_interview_status", "candidates", ["interview_status"])
    op.create_index("ix_candidates_expected_city", "candidates", ["expected_city"])
    op.create_index("ix_candidates_reviewed_at", "candidates", ["reviewed_at"])
    op.create_index("ix_candidates_name", "candidates", ["name"])
    op.create_index("ix_candidates_scored_at", "candidates", ["scored_at"])

    # ── positions 表 ──
    op.create_index("ix_positions_team_id", "positions", ["team_id"])
    op.create_index("ix_positions_status", "positions", ["status"])
    op.create_index("ix_positions_direction_id", "positions", ["direction_id"])
    op.create_index("ix_positions_created_by", "positions", ["created_by"])

    # ── position_grants 表 ──
    op.create_index("ix_position_grants_user_id", "position_grants", ["user_id"])
    op.create_index("ix_position_grants_position_user", "position_grants", ["position_id", "user_id"])

    # ── teams 表 ──
    op.create_index("ix_teams_manager_user_id", "teams", ["manager_user_id"])

    # ── candidate_follow_ups 表 ──
    op.create_index("ix_candidate_follow_ups_candidate_id", "candidate_follow_ups", ["candidate_id"])

    # ── candidate_transfers 表 ──
    op.create_index("ix_candidate_transfers_status", "candidate_transfers", ["status"])
    op.create_index("ix_candidate_transfers_to_manager", "candidate_transfers", ["to_manager_id", "status"])
    op.create_index("ix_candidate_transfers_candidate", "candidate_transfers", ["candidate_id"])

    # ── org_memberships 表 ──
    op.create_index("ix_org_memberships_org_type_org_id", "org_memberships", ["org_type", "org_id"])

    # ── notifications 表 ──
    op.create_index("ix_notifications_user_id", "notifications", ["user_id", "is_read"])

    # ── hr_permissions 表（UniqueConstraint 已含 user_id+team_id，补单字段前导索引） ──
    op.create_index("ix_hr_permissions_user_id", "hr_permissions", ["user_id"])


def downgrade():
    op.drop_index("ix_hr_permissions_user_id")
    op.drop_index("ix_notifications_user_id")
    op.drop_index("ix_org_memberships_org_type_org_id")
    op.drop_index("ix_candidate_transfers_candidate")
    op.drop_index("ix_candidate_transfers_to_manager")
    op.drop_index("ix_candidate_transfers_status")
    op.drop_index("ix_candidate_follow_ups_candidate_id")
    op.drop_index("ix_teams_manager_user_id")
    op.drop_index("ix_position_grants_position_user")
    op.drop_index("ix_position_grants_user_id")
    op.drop_index("ix_positions_created_by")
    op.drop_index("ix_positions_direction_id")
    op.drop_index("ix_positions_status")
    op.drop_index("ix_positions_team_id")
    op.drop_index("ix_candidates_scored_at")
    op.drop_index("ix_candidates_name")
    op.drop_index("ix_candidates_reviewed_at")
    op.drop_index("ix_candidates_expected_city")
    op.drop_index("ix_candidates_interview_status")
    op.drop_index("ix_candidates_created_at")
    op.drop_index("ix_candidates_position_status")
    op.drop_index("ix_candidates_status")
    op.drop_index("ix_candidates_position_id")
