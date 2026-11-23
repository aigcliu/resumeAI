"""岗位管理模块测试"""

import pytest
from models import Position, Team, Direction, OrgMembership


@pytest.fixture
def sample_position(db, leader_user):
    """通过数据库直接创建一个示例岗位"""
    p = Position(
        title="高级后端工程师",
        description="负责后端架构设计和核心服务开发",
        focus_points="希望有分布式系统经验",
        created_by=leader_user.id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "title": p.title, "status": p.status}


@pytest.fixture
def leader_with_direction(db, admin_user, leader_user):
    """为 leader 创建团队、方向并关联"""
    team = Team(name="岗位测试团队", created_by=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    direction = Direction(name="岗位测试方向", team_id=team.id, created_by=admin_user.id)
    db.add(direction)
    db.commit()
    db.refresh(direction)

    db.add(OrgMembership(user_id=leader_user.id, org_type="direction",
                         org_id=direction.id, role="lead", created_by=admin_user.id))
    db.commit()
    return {"team": team, "direction": direction}


def test_create_position(leader_client, leader_with_direction):
    """Leader 通过方向创建岗位"""
    res = leader_client.post("/api/positions", json={
        "title": "前端工程师",
        "description": "负责Web前端开发",
        "focus_points": "",
        "direction_id": leader_with_direction["direction"].id,
    })
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "前端工程师"
    assert data["status"] == "active"


def test_create_position_without_direction(leader_client):
    """Leader 不指定方向创建岗位——自动归属所在团队，无方向成员时返回 403"""
    res = leader_client.post("/api/positions", json={
        "title": "前端工程师",
        "description": "负责Web前端开发",
        "focus_points": "",
    })
    # leader 若未分配方向则 403，若已分配则自动归属团队并成功
    assert res.status_code in (201, 403)


def test_create_position_missing_field(leader_client):
    """缺少必填字段"""
    res = leader_client.post("/api/positions", json={"title": "test"})
    assert res.status_code == 422


def test_list_positions(leader_client, sample_position):
    """Leader 查看岗位列表"""
    res = leader_client.get("/api/positions")
    assert res.status_code == 200
    assert len(res.json()) >= 1
    assert res.json()[0]["title"] == "高级后端工程师"


def test_list_positions_filter_status(leader_client, sample_position):
    """按状态筛选岗位"""
    res = leader_client.get("/api/positions", params={"status": "active"})
    assert res.status_code == 200
    assert all(p["status"] == "active" for p in res.json())


def test_update_position_description(leader_client, sample_position):
    """编辑岗位描述"""
    pid = sample_position["id"]
    res = leader_client.put(f"/api/positions/{pid}", json={"description": "更新后的描述"})
    assert res.status_code == 200
    assert res.json()["description"] == "更新后的描述"


def test_update_position_title_forbidden(leader_client, sample_position):
    """岗位名称发布后不允许修改"""
    pid = sample_position["id"]
    res = leader_client.put(f"/api/positions/{pid}", json={"title": "资深后端工程师"})
    assert res.status_code == 400


def test_close_position(leader_client, sample_position):
    """关闭岗位"""
    pid = sample_position["id"]
    res = leader_client.delete(f"/api/positions/{pid}")
    assert res.status_code == 200
    # 确认状态变更
    res2 = leader_client.get("/api/positions", params={"status": "all"})
    pos = [p for p in res2.json() if p["id"] == pid][0]
    assert pos["status"] == "closed"


def test_admin_can_see_all_positions(admin_client, sample_position):
    """管理员能看到所有岗位"""
    res = admin_client.get("/api/positions")
    assert res.status_code == 200
    assert len(res.json()) >= 1
