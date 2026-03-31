"""岗位管理模块测试"""

import pytest
from models import Position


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


def test_create_position(leader_client):
    """Leader 创建岗位"""
    res = leader_client.post("/api/positions", json={
        "title": "前端工程师",
        "description": "负责Web前端开发",
        "focus_points": "",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "前端工程师"
    assert data["status"] == "active"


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
