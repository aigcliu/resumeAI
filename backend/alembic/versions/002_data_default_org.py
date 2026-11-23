"""002 data migration - 默认组织结构

Revision ID: 002_default_org
Revises: 001_initial
Create Date: 2026-04-03
"""
from alembic import op
import sqlalchemy as sa


revision = '002_default_org'
down_revision = '001_initial'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建默认团队和方向，迁移现有岗位和用户（幂等）"""
    conn = op.get_bind()

    # 检查是否已有团队（幂等）
    team_count = conn.execute(sa.text("SELECT COUNT(*) FROM teams")).scalar()
    if team_count > 0:
        return  # 已迁移

    admin_row = conn.execute(sa.text("SELECT id FROM users WHERE role='admin' LIMIT 1")).fetchone()
    if not admin_row:
        return  # 无 admin 用户，跳过
    admin_id = admin_row[0]

    # 创建默认团队
    conn.execute(sa.text(
        "INSERT INTO teams (name, description, status, created_by, created_at, updated_at) "
        "VALUES ('默认团队', '系统升级自动创建的默认团队', 'active', :aid, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    ), {"aid": admin_id})
    conn.commit()
    team_id = conn.execute(sa.text("SELECT id FROM teams WHERE name='默认团队'")).scalar()

    # 创建默认方向
    conn.execute(sa.text(
        "INSERT INTO directions (name, description, team_id, status, created_by, created_at, updated_at) "
        "VALUES ('默认方向', '系统升级自动创建的默认方向', :tid, 'active', :aid, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    ), {"tid": team_id, "aid": admin_id})
    conn.commit()
    direction_id = conn.execute(sa.text("SELECT id FROM directions WHERE name='默认方向'")).scalar()

    # 将无组织的岗位关联到默认方向
    conn.execute(sa.text(
        "UPDATE positions SET team_id = :tid, direction_id = :did WHERE team_id IS NULL"
    ), {"tid": team_id, "did": direction_id})

    # 将 leader 添加到默认方向
    leaders = conn.execute(sa.text("SELECT id FROM users WHERE role='leader'")).fetchall()
    for row in leaders:
        conn.execute(sa.text(
            "INSERT OR IGNORE INTO org_memberships (user_id, org_type, org_id, role, created_by, created_at) "
            "VALUES (:uid, 'direction', :did, 'lead', :aid, CURRENT_TIMESTAMP)"
        ), {"uid": row[0], "did": direction_id, "aid": admin_id})

    # 将 member 添加到默认方向
    members = conn.execute(sa.text("SELECT id FROM users WHERE role='member'")).fetchall()
    for row in members:
        conn.execute(sa.text(
            "INSERT OR IGNORE INTO org_memberships (user_id, org_type, org_id, role, created_by, created_at) "
            "VALUES (:uid, 'direction', :did, 'member', :aid, CURRENT_TIMESTAMP)"
        ), {"uid": row[0], "did": direction_id, "aid": admin_id})

    conn.commit()


def downgrade() -> None:
    pass  # 数据迁移不回滚
