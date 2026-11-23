"""系统管理模块测试"""

import pytest
from models import User, Position, Candidate, Team, EmailFetchLog
from auth import hash_password, create_access_token


@pytest.fixture
def sys_data(db, admin_user):
    """创建系统统计所需的数据"""
    team = Team(name="系统测试团队", created_by=admin_user.id, manager_user_id=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    pos = Position(title="系统测试岗位", description="测试", created_by=admin_user.id, team_id=team.id)
    db.add(pos)
    db.commit()
    db.refresh(pos)

    for i in range(5):
        c = Candidate(
            name=f"候选人{i}",
            resume_file_path=f"/tmp/r{i}.pdf",
            original_filename=f"r{i}.pdf",
            position_id=pos.id,
            status="pending" if i < 3 else "approved",
            job_match_score=70 + i * 5,
            ability_score=60 + i * 5,
            school_level="985档次" if i % 2 == 0 else "211档次",
            candidate_priority="高" if i < 2 else "中",
        )
        db.add(c)
    db.commit()

    return {"team": team, "position": pos}


@pytest.fixture
def manager_sys(db, sys_data):
    """创建 manager 用户并设为团队经理"""
    mgr = User(username="sysmgr", password_hash=hash_password("m"),
               role="manager", display_name="系统经理")
    db.add(mgr)
    db.commit()
    db.refresh(mgr)

    sys_data["team"].manager_user_id = mgr.id
    db.commit()

    token = create_access_token({"user_id": mgr.id, "role": "manager"})
    return {"user": mgr, "token": token}


# ── Stats 端点 ──

def test_stats_admin(admin_client, sys_data):
    """Admin 查看系统统计"""
    res = admin_client.get("/api/system/stats")
    assert res.status_code == 200
    data = res.json()
    assert data["total_positions"] >= 1
    assert data["total_candidates"] >= 5


def test_stats_manager(client, manager_sys):
    """Manager 查看系统统计（限本团队）"""
    client.headers["Authorization"] = f"Bearer {manager_sys['token']}"
    res = client.get("/api/system/stats")
    assert res.status_code == 200
    data = res.json()
    assert data["total_positions"] >= 1


def test_stats_leader_forbidden(leader_client):
    """Leader 不能查看系统统计"""
    res = leader_client.get("/api/system/stats")
    assert res.status_code == 403


# ── Analytics 端点 ──

def test_analytics_admin(admin_client, sys_data):
    """Admin 查看数据分析"""
    res = admin_client.get("/api/system/analytics")
    assert res.status_code == 200
    data = res.json()
    assert "daily_trend" in data
    assert "status_distribution" in data
    assert "school_distribution" in data
    assert "priority_distribution" in data
    assert "position_ranking" in data


def test_analytics_manager(client, manager_sys):
    """Manager 查看数据分析"""
    client.headers["Authorization"] = f"Bearer {manager_sys['token']}"
    res = client.get("/api/system/analytics")
    assert res.status_code == 200
    data = res.json()
    assert "daily_trend" in data


def test_analytics_leader_forbidden(leader_client):
    """Leader 不能查看数据分析"""
    res = leader_client.get("/api/system/analytics")
    assert res.status_code == 403


# ── Email Status 端点 ──

def test_email_status_admin(admin_client):
    """Admin 查看邮件拉取状态"""
    res = admin_client.get("/api/system/email-status")
    assert res.status_code == 200


def test_email_status_non_admin(leader_client):
    """非 admin 不能查看邮件状态"""
    res = leader_client.get("/api/system/email-status")
    assert res.status_code == 403


# ── Resume Inbox 端点 ──

def test_resume_inbox_logged_in(leader_client, monkeypatch):
    """登录用户可获取简历投递邮箱"""
    from config import settings
    monkeypatch.setattr(settings, "RESUME_INBOX", "hr@example.com")
    res = leader_client.get("/api/system/resume-inbox")
    assert res.status_code == 200
    assert res.json()["email"] == "hr@example.com"


def test_resume_inbox_anonymous(client):
    """未登录不能获取简历投递邮箱"""
    res = client.get("/api/system/resume-inbox")
    assert res.status_code in (401, 403)
