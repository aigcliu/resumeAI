"""认证高级操作测试：修改密码、编辑用户、删除用户"""

import pytest
from models import User, HRPermission, PositionGrant, OrgMembership, Team
from auth import hash_password, create_access_token


@pytest.fixture
def editable_user(db):
    user = User(username="editme", password_hash=hash_password("old123"),
                role="member", display_name="待编辑")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def editable_token(editable_user):
    return create_access_token({"user_id": editable_user.id, "role": "member"})


# ── 修改密码 ──

def test_change_password_success(client, editable_user, editable_token):
    """正确修改密码"""
    client.headers["Authorization"] = f"Bearer {editable_token}"
    res = client.put("/api/auth/change-password", json={
        "old_password": "old123",
        "new_password": "new456",
    })
    assert res.status_code == 200

    # 验证新密码可以登录
    client.headers.clear()
    res2 = client.post("/api/auth/login", json={
        "username": "editme", "password": "new456"
    })
    assert res2.status_code == 200


def test_change_password_wrong_old(client, editable_user, editable_token):
    """旧密码错误"""
    client.headers["Authorization"] = f"Bearer {editable_token}"
    res = client.put("/api/auth/change-password", json={
        "old_password": "wrong",
        "new_password": "new456",
    })
    assert res.status_code == 400


def test_change_password_too_short(client, editable_user, editable_token):
    """新密码太短"""
    client.headers["Authorization"] = f"Bearer {editable_token}"
    res = client.put("/api/auth/change-password", json={
        "old_password": "old123",
        "new_password": "12",
    })
    assert res.status_code in (400, 422)


# ── 编辑用户 ──

def test_admin_update_user_display_name(admin_client, editable_user):
    """Admin 修改用户显示名"""
    res = admin_client.put(f"/api/auth/users/{editable_user.id}",
                           json={"display_name": "新名字"})
    assert res.status_code == 200
    assert res.json()["display_name"] == "新名字"


def test_admin_update_user_role(admin_client, editable_user):
    """Admin 修改用户角色"""
    res = admin_client.put(f"/api/auth/users/{editable_user.id}",
                           json={"role": "leader"})
    assert res.status_code == 200
    assert res.json()["role"] == "leader"


def test_admin_reset_user_password(admin_client, editable_user):
    """Admin 重置用户密码"""
    res = admin_client.put(f"/api/auth/users/{editable_user.id}",
                           json={"password": "reset123"})
    assert res.status_code == 200


def test_leader_can_update_lower_user(leader_client, editable_user):
    """Leader 可以编辑 member 用户的显示名"""
    res = leader_client.put(f"/api/auth/users/{editable_user.id}",
                            json={"display_name": "新名字"})
    assert res.status_code == 200


def test_leader_cannot_update_same_level(leader_client, db):
    """Leader 不能编辑同级用户"""
    other_leader = User(username="otherleader", password_hash=hash_password("l"),
                        role="leader", display_name="另一Leader")
    db.add(other_leader)
    db.commit()
    db.refresh(other_leader)
    res = leader_client.put(f"/api/auth/users/{other_leader.id}",
                            json={"display_name": "黑客"})
    assert res.status_code == 403


# ── 删除用户 ──

def test_admin_delete_user(admin_client, editable_user):
    """Admin 删除用户"""
    res = admin_client.delete(f"/api/auth/users/{editable_user.id}")
    assert res.status_code == 200

    # 验证已删除
    users = admin_client.get("/api/auth/users")
    user_ids = [u["id"] for u in users.json()]
    assert editable_user.id not in user_ids


def test_admin_delete_user_cascades(admin_client, editable_user, db, admin_user):
    """删除用户同时清理关联的授权和成员关系"""
    team = Team(name="级联测试团队", created_by=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    db.add(HRPermission(user_id=editable_user.id, team_id=team.id, granted_by=admin_user.id))
    db.add(OrgMembership(user_id=editable_user.id, org_type="team",
                         org_id=team.id, role="member", created_by=admin_user.id))
    db.commit()

    res = admin_client.delete(f"/api/auth/users/{editable_user.id}")
    assert res.status_code == 200

    # 验证关联记录已清理
    assert db.query(HRPermission).filter(HRPermission.user_id == editable_user.id).count() == 0
    assert db.query(OrgMembership).filter(OrgMembership.user_id == editable_user.id).count() == 0


def test_leader_can_delete_member(leader_client, editable_user):
    """Leader 可以删除 member 用户"""
    res = leader_client.delete(f"/api/auth/users/{editable_user.id}")
    assert res.status_code == 200


def test_leader_cannot_delete_same_level(leader_client, db):
    """Leader 不能删除同级用户"""
    other_leader = User(username="otherleader2", password_hash=hash_password("l"),
                        role="leader", display_name="另一Leader")
    db.add(other_leader)
    db.commit()
    db.refresh(other_leader)
    res = leader_client.delete(f"/api/auth/users/{other_leader.id}")
    assert res.status_code == 403


def test_cannot_delete_self(admin_client, admin_user):
    """不能删除自己"""
    res = admin_client.delete(f"/api/auth/users/{admin_user.id}")
    assert res.status_code == 400
