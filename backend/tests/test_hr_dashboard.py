"""HR 面试管理模块测试"""

import pytest
from models import User, Team, Position, Candidate, HRPermission
from auth import hash_password, create_access_token


@pytest.fixture
def hr_setup(db):
    """创建完整的 HR 测试场景"""
    admin = User(username="adm", password_hash=hash_password("a"), role="admin", display_name="Admin")
    db.add(admin)
    db.commit()
    db.refresh(admin)

    team = Team(name="测试团队", created_by=admin.id, manager_user_id=admin.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    hr_user = User(username="hruser", password_hash=hash_password("h"), role="member", display_name="HR测试")
    db.add(hr_user)
    db.commit()
    db.refresh(hr_user)

    db.add(HRPermission(user_id=hr_user.id, team_id=team.id, granted_by=admin.id))
    db.commit()

    pos = Position(title="测试岗位", description="测试", created_by=admin.id, team_id=team.id)
    db.add(pos)
    db.commit()
    db.refresh(pos)

    # 创建 exported 候选人
    for i in range(3):
        c = Candidate(
            name=f"候选人{i}",
            resume_file_path=f"/tmp/resume{i}.pdf",
            original_filename=f"resume{i}.pdf",
            position_id=pos.id,
            status="exported",
            interview_status="待跟进面试" if i == 0 else None,
        )
        db.add(c)
    db.commit()

    token = create_access_token({"user_id": hr_user.id, "role": "member"})
    admin_token = create_access_token({"user_id": admin.id, "role": "admin"})
    return {
        "admin": admin, "hr_user": hr_user, "team": team, "position": pos,
        "hr_token": token, "admin_token": admin_token,
    }


def test_hr_dashboard_stats(client, hr_setup):
    """HR dashboard 统计数据"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/dashboard")
    assert res.status_code == 200
    data = res.json()
    assert "total_pending" in data
    assert data["total_pending"] >= 1


def test_hr_candidates_list(client, hr_setup):
    """HR 候选人列表"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/candidates")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 3
    assert all(isinstance(c["candidate_id"], int) for c in data["items"])


def test_hr_candidates_filter_by_status(client, hr_setup):
    """HR 按面试状态筛选"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/candidates", params={"interview_status": "待跟进面试"})
    assert res.status_code == 200
    assert res.json()["total"] >= 1


def test_hr_positions(client, hr_setup):
    """HR 可查看的岗位列表"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/positions")
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_hr_teams(client, hr_setup):
    """HR 可查看的团队列表"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/teams")
    assert res.status_code == 200
    assert len(res.json()) >= 1


def test_hr_statuses(client, hr_setup):
    """HR 面试状态列表"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    res = client.get("/api/hr/statuses")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_hr_batch_update(client, hr_setup, db):
    """HR 批量更新面试状态"""
    client.headers["Authorization"] = f"Bearer {hr_setup['hr_token']}"
    candidates = db.query(Candidate).filter(Candidate.position_id == hr_setup['position'].id).all()
    cid = candidates[0].id
    res = client.post("/api/hr/batch-update", json={
        "updates": [{"candidate_id": cid, "interview_status": "已跟进面试"}]
    })
    assert res.status_code == 200
    assert res.json()["success_count"] >= 1


def test_no_hr_permission_denied(client, db):
    """没有 HR 权限的用户不能访问 HR 功能"""
    normal = User(username="normal", password_hash=hash_password("n"), role="member", display_name="普通")
    db.add(normal)
    db.commit()
    db.refresh(normal)
    token = create_access_token({"user_id": normal.id, "role": "member"})
    client.headers["Authorization"] = f"Bearer {token}"
    res = client.get("/api/hr/dashboard")
    assert res.status_code == 403


def test_admin_auto_hr_access(client, hr_setup):
    """Admin 自动具备 HR 权限"""
    client.headers["Authorization"] = f"Bearer {hr_setup['admin_token']}"
    res = client.get("/api/hr/dashboard")
    assert res.status_code == 200
