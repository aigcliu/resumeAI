"""岗位高级操作测试：重开、永久删除、授权、批量移动"""

import pytest
from models import User, Position, Team, PositionGrant, Candidate
from auth import hash_password, create_access_token


@pytest.fixture
def team_with_positions(db, admin_user):
    """创建团队和岗位"""
    team = Team(name="测试团队", created_by=admin_user.id, manager_user_id=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    pos = Position(title="待操作岗位", description="测试", created_by=admin_user.id, team_id=team.id)
    db.add(pos)
    db.commit()
    db.refresh(pos)

    return {"team": team, "position": pos}


@pytest.fixture
def target_team(db, admin_user):
    """目标团队"""
    t = Team(name="目标团队", created_by=admin_user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@pytest.fixture
def grant_user(db):
    """用于授权的普通用户"""
    u = User(username="grantee", password_hash=hash_password("g"),
             role="leader", display_name="授权用户")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


# ── 重开岗位 ──

def test_reopen_position(admin_client, team_with_positions, db):
    """重开已关闭岗位"""
    pos = team_with_positions["position"]
    pos.status = "closed"
    db.commit()

    res = admin_client.post(f"/api/positions/{pos.id}/reopen")
    assert res.status_code == 200

    # 验证状态
    detail = admin_client.get("/api/positions", params={"status": "all"})
    found = [p for p in detail.json() if p["id"] == pos.id]
    assert found[0]["status"] == "active"


def test_reopen_active_position(admin_client, team_with_positions):
    """重开活跃岗位应报错或无效"""
    pid = team_with_positions["position"].id
    res = admin_client.post(f"/api/positions/{pid}/reopen")
    assert res.status_code in (200, 400)


# ── 永久删除 ──

def test_permanent_delete_position(admin_client, team_with_positions, db):
    """永久删除已关闭岗位"""
    pos = team_with_positions["position"]
    pos.status = "closed"
    db.commit()

    res = admin_client.delete(f"/api/positions/{pos.id}/permanent")
    assert res.status_code == 200


def test_permanent_delete_active_rejected(admin_client, team_with_positions):
    """活跃岗位不能永久删除"""
    pid = team_with_positions["position"].id
    res = admin_client.delete(f"/api/positions/{pid}/permanent")
    assert res.status_code == 400


# ── 岗位授权 ──

def test_grant_position(admin_client, team_with_positions, grant_user):
    """授权用户访问岗位"""
    pid = team_with_positions["position"].id
    res = admin_client.post(f"/api/positions/{pid}/grants",
                            json={"user_id": grant_user.id, "level": "read"})
    assert res.status_code == 200


def test_revoke_position_grant(admin_client, team_with_positions, grant_user, db):
    """撤销岗位授权"""
    pid = team_with_positions["position"].id
    db.add(PositionGrant(position_id=pid, user_id=grant_user.id,
                         granted_by=1, level="read"))
    db.commit()

    res = admin_client.delete(f"/api/positions/{pid}/grants/{grant_user.id}")
    assert res.status_code == 200


def test_grant_position_nonexistent_user(admin_client, team_with_positions):
    """授权不存在的用户"""
    pid = team_with_positions["position"].id
    res = admin_client.post(f"/api/positions/{pid}/grants",
                            json={"user_id": 99999, "level": "read"})
    assert res.status_code == 404


# ── 批量移动 ──

def test_batch_move_positions(admin_client, team_with_positions, target_team):
    """Admin 批量移动岗位到目标团队"""
    pid = team_with_positions["position"].id
    res = admin_client.post("/api/positions/batch-move",
                            json={"position_ids": [pid], "target_team_id": target_team.id})
    assert res.status_code == 200


def test_batch_move_non_admin(leader_client, team_with_positions, target_team):
    """非 admin 不能批量移动"""
    pid = team_with_positions["position"].id
    res = leader_client.post("/api/positions/batch-move",
                             json={"position_ids": [pid], "target_team_id": target_team.id})
    assert res.status_code == 403
