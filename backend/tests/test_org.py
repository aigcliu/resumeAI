"""组织管理模块测试"""

import pytest
from models import Team, Direction, OrgMembership, User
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
    user = User(username="testmember", password_hash=hash_password("mem123"),
                role="member", display_name="测试成员")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def sample_team(db, admin_user):
    team = Team(name="测试团队", description="单测用", created_by=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


@pytest.fixture
def sample_direction(db, sample_team, admin_user):
    d = Direction(name="测试方向", team_id=sample_team.id, created_by=admin_user.id)
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


# ── 团队 CRUD ──

def test_admin_create_team(admin_client):
    res = admin_client.post("/api/org/teams", json={"name": "新团队", "description": "测试"})
    assert res.status_code == 200
    assert res.json()["name"] == "新团队"


def test_create_team_duplicate_name(admin_client, sample_team):
    res = admin_client.post("/api/org/teams", json={"name": "测试团队"})
    assert res.status_code == 400


def test_manager_cannot_create_team(manager_client):
    res = manager_client.post("/api/org/teams", json={"name": "非法团队"})
    assert res.status_code == 403


def test_list_teams(admin_client, sample_team):
    res = admin_client.get("/api/org/teams")
    assert res.status_code == 200
    names = [t["name"] for t in res.json()]
    assert "测试团队" in names


def test_update_team(admin_client, sample_team):
    res = admin_client.put(f"/api/org/teams/{sample_team.id}", json={"name": "改名团队"})
    assert res.status_code == 200
    assert res.json()["name"] == "改名团队"


def test_archive_team(admin_client, sample_team):
    res = admin_client.delete(f"/api/org/teams/{sample_team.id}")
    assert res.status_code == 200


def test_assign_team_manager(admin_client, sample_team, manager_user):
    res = admin_client.put(f"/api/org/teams/{sample_team.id}/manager",
                           json={"user_id": manager_user.id})
    assert res.status_code == 200


# ── 方向 CRUD ──

def test_create_direction(admin_client, sample_team):
    res = admin_client.post(f"/api/org/teams/{sample_team.id}/directions",
                            json={"name": "NLP方向", "description": "自然语言处理"})
    assert res.status_code == 200
    assert res.json()["name"] == "NLP方向"


def test_create_direction_duplicate(admin_client, sample_team, sample_direction):
    res = admin_client.post(f"/api/org/teams/{sample_team.id}/directions",
                            json={"name": "测试方向"})
    assert res.status_code == 400


def test_list_directions(admin_client, sample_team, sample_direction):
    res = admin_client.get(f"/api/org/teams/{sample_team.id}/directions")
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_update_direction(admin_client, sample_direction):
    res = admin_client.put(f"/api/org/directions/{sample_direction.id}",
                           json={"name": "改名方向"})
    assert res.status_code == 200
    assert res.json()["name"] == "改名方向"


def test_archive_direction(admin_client, sample_direction):
    res = admin_client.delete(f"/api/org/directions/{sample_direction.id}")
    assert res.status_code == 200


# ── 成员管理 ──

def test_add_team_member(admin_client, sample_team, member_user):
    res = admin_client.post(f"/api/org/teams/{sample_team.id}/members",
                            json={"user_id": member_user.id, "role": "member"})
    assert res.status_code == 200


def test_add_duplicate_member(admin_client, sample_team, member_user, db):
    db.add(OrgMembership(user_id=member_user.id, org_type="team",
                         org_id=sample_team.id, role="member", created_by=1))
    db.commit()
    res = admin_client.post(f"/api/org/teams/{sample_team.id}/members",
                            json={"user_id": member_user.id, "role": "member"})
    assert res.status_code == 400


def test_list_team_members(admin_client, sample_team, member_user, db):
    db.add(OrgMembership(user_id=member_user.id, org_type="team",
                         org_id=sample_team.id, role="member", created_by=1))
    db.commit()
    res = admin_client.get(f"/api/org/teams/{sample_team.id}/members")
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_remove_team_member(admin_client, sample_team, member_user, db):
    db.add(OrgMembership(user_id=member_user.id, org_type="team",
                         org_id=sample_team.id, role="member", created_by=1))
    db.commit()
    res = admin_client.delete(f"/api/org/teams/{sample_team.id}/members/{member_user.id}")
    assert res.status_code == 200


# ── 组织树 ──

def test_org_tree(admin_client, sample_team, sample_direction):
    res = admin_client.get("/api/org/tree")
    assert res.status_code == 200
    teams = res.json()
    assert any(t["name"] == "测试团队" for t in teams)
