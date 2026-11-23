"""003 data migration - HR 角色转换

Revision ID: 003_hr_role
Revises: 002_default_org
Create Date: 2026-04-03
"""
from alembic import op
import sqlalchemy as sa


revision = '003_hr_role'
down_revision = '002_default_org'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """将 hr 角色用户转为 member + HRPermission（幂等）"""
    conn = op.get_bind()

    hr_count = conn.execute(sa.text("SELECT COUNT(*) FROM users WHERE role='hr'")).scalar()
    if hr_count == 0:
        return

    hr_users = conn.execute(sa.text("SELECT id FROM users WHERE role='hr'")).fetchall()
    active_team_ids = [r[0] for r in conn.execute(sa.text("SELECT id FROM teams WHERE status='active'")).fetchall()]
    admin_row = conn.execute(sa.text("SELECT id FROM users WHERE role='admin' LIMIT 1")).fetchone()
    admin_id = admin_row[0] if admin_row else 1

    for row in hr_users:
        uid = row[0]
        granted_teams = conn.execute(sa.text(
            "SELECT DISTINCT p.team_id FROM position_grants pg "
            "JOIN positions p ON pg.position_id = p.id "
            "WHERE pg.user_id = :uid AND p.team_id IS NOT NULL"
        ), {"uid": uid}).fetchall()
        team_ids = [r[0] for r in granted_teams] if granted_teams else active_team_ids

        for tid in team_ids:
            conn.execute(sa.text(
                "INSERT OR IGNORE INTO hr_permissions (user_id, team_id, granted_by, created_at) "
                "VALUES (:uid, :tid, :aid, CURRENT_TIMESTAMP)"
            ), {"uid": uid, "tid": tid, "aid": admin_id})

        conn.execute(sa.text("UPDATE users SET role='member' WHERE id = :uid"), {"uid": uid})

    conn.commit()


def downgrade() -> None:
    pass  # 数据迁移不回滚
