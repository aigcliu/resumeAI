"""HR 权限管理模块测试"""

import pytest
from models import User, Team, HRPermission, OrgMembership
from auth import hash_password, create_access_token


@pytest.fixture
def manager_user(db):
    user = User(username="testmanager", password_hash=hash_password("mgr123"),
                role="manager", display_name="测试经理")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def manager_token(manager_user):
    return create_access_token({"user_id": manager_user.id, "role": "manager"})


@pytest.fixture
def manager_client(client, manager_token):
    client.headers["Authorization"] = f"Bearer {manager_token}"
    return client


@pytest.fixture
def member_user(db):
    user = User(username="testmember", password_hash=hash_password("m123"),
                role="member", display_name="测试成员")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def leader_user2(db):
    user = User(username="testleader2", password_hash=hash_password("l123"),
                role="leader", display_name="测试Leader2")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def team_a(db, admin_user, manager_user):
    """A 团队，由 manager_user 管理"""
    t = Team(name="A团队", created_by=admin_user.id, manager_user_id=manager_user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@pytest.fixture
def team_b(db, admin_user):
    """B 团队，无 manager"""
    t = Team(name="B团队", created_by=admin_user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@pytest.fixture
def hr_team(db, admin_user):
    """HR招聘组"""
    t = Team(name="HR招聘组", created_by=admin_user.id)
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


@pytest.fixture
def team_a_with_member(team_a, member_user, db):
    """A 团队中添加 member"""
    db.add(OrgMembership(user_id=member_user.id, org_type="team",
                         org_id=team_a.id, role="member", created_by=1))
    db.commit()
    return team_a


# ── Admin 测试 ──

def test_admin_grant_any_team(admin_client, team_a, member_user):
    """Admin 可给任意用户授予任意团队 HR 权限"""
    res = admin_client.post("/api/hr-permissions",
                            json={"user_id": member_user.id, "team_id": team_a.id})
    assert res.status_code == 200
    assert res.json()["user_id"] == member_user.id
    assert res.json()["team_id"] == team_a.id


def test_admin_list_all_permissions(admin_client, team_a, member_user, db):
    """Admin 可查看所有 HR 权限"""
    db.add(HRPermission(user_id=member_user.id, team_id=team_a.id, granted_by=1))
    db.commit()
    res = admin_client.get("/api/hr-permissions")
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_admin_revoke(admin_client, team_a, member_user, db):
    """Admin 可撤销 HR 权限"""
    perm = HRPermission(user_id=member_user.id, team_id=team_a.id, granted_by=1)
    db.add(perm)
    db.commit()
    db.refresh(perm)
    res = admin_client.delete(f"/api/hr-permissions/{perm.id}")
    assert res.status_code == 200


def test_cannot_grant_admin_user(admin_client, team_a, admin_user):
    """不能为 admin 角色用户授予 HR 权限（已自动具备）"""
    res = admin_client.post("/api/hr-permissions",
                            json={"user_id": admin_user.id, "team_id": team_a.id})
    assert res.status_code == 400


def test_cannot_grant_manager_user(admin_client, team_a, manager_user):
    """不能为 manager 角色用户授予 HR 权限（已自动具备）"""
    res = admin_client.post("/api/hr-permissions",
                            json={"user_id": manager_user.id, "team_id": team_a.id})
    assert res.status_code == 400


def test_duplicate_grant_rejected(admin_client, team_a, member_user, db):
    """不能重复授予"""
    db.add(HRPermission(user_id=member_user.id, team_id=team_a.id, granted_by=1))
    db.commit()
    res = admin_client.post("/api/hr-permissions",
                            json={"user_id": member_user.id, "team_id": team_a.id})
    assert res.status_code == 400


# ── Manager 权限边界测试 ──

def test_manager_grant_own_team(manager_client, team_a_with_member, member_user, hr_team):
    """普通 manager 可对本团队成员授予本团队 HR 权限"""
    res = manager_client.post("/api/hr-permissions",
                              json={"user_id": member_user.id, "team_id": team_a_with_member.id})
    assert res.status_code == 200


def test_manager_cannot_grant_other_team(manager_client, team_b, member_user, team_a, hr_team):
    """普通 manager 不能授予非本团队的 HR 权限"""
    res = manager_client.post("/api/hr-permissions",
                              json={"user_id": member_user.id, "team_id": team_b.id})
    assert res.status_code == 403


def test_manager_list_only_own_team(manager_client, team_a, team_b, member_user, db, admin_user):
    """Manager 只能看到本团队的 HR 权限"""
    u2 = User(username="other", password_hash=hash_password("x"), role="member", display_name="其他")
    db.add(u2)
    db.commit()
    db.refresh(u2)
    db.add(HRPermission(user_id=member_user.id, team_id=team_a.id, granted_by=admin_user.id))
    db.add(HRPermission(user_id=u2.id, team_id=team_b.id, granted_by=admin_user.id))
    db.commit()
    res = manager_client.get("/api/hr-permissions")
    assert res.status_code == 200
    data = res.json()
    assert all(p["team_id"] == team_a.id for p in data)


# ── HR招聘组 manager 测试 ──

def test_hr_manager_grant_any_team(db, hr_team, team_a, admin_user):
    """HR招聘组 manager 可授予任意团队 HR 权限给 HR招聘组成员"""
    hr_mgr = User(username="hrmgr", password_hash=hash_password("hr123"),
                  role="manager", display_name="HR经理")
    db.add(hr_mgr)
    db.commit()
    db.refresh(hr_mgr)
    hr_team.manager_user_id = hr_mgr.id
    db.commit()

    hr_member = User(username="hrmem", password_hash=hash_password("hr123"),
                     role="member", display_name="HR成员")
    db.add(hr_member)
    db.commit()
    db.refresh(hr_member)
    db.add(OrgMembership(user_id=hr_member.id, org_type="team",
                         org_id=hr_team.id, role="member", created_by=admin_user.id))
    db.commit()

    from tests.conftest import _test_client
    token = create_access_token({"user_id": hr_mgr.id, "role": "manager"})
    _test_client.headers["Authorization"] = f"Bearer {token}"

    res = _test_client.post("/api/hr-permissions",
                            json={"user_id": hr_member.id, "team_id": team_a.id})
    assert res.status_code == 200
    assert res.json()["team_id"] == team_a.id


# ── Grant Options 测试 ──

def test_admin_grant_options(admin_client, team_a, team_b, member_user):
    """Admin 的 grant-options 返回所有用户和团队"""
    res = admin_client.get("/api/hr-permissions/grant-options")
    assert res.status_code == 200
    data = res.json()
    assert len(data["teams"]) >= 2
    user_ids = [u["id"] for u in data["users"]]
    assert member_user.id in user_ids


def test_leader_cannot_access_hr_permissions(leader_client):
    """Leader 不能访问 HR 权限管理"""
    res = leader_client.get("/api/hr-permissions")
    assert res.status_code == 403
