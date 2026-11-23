"""候选人高级操作测试：搜索、查看标记、反馈、HR更新、删除、改名、评论、重复检测、批量状态"""

import json
import tempfile
import pytest
from models import (
    User, Position, Candidate, CandidateFollowUp, Team,
    PositionGrant, HRPermission, OrgMembership,
)
from auth import hash_password, create_access_token


@pytest.fixture
def team_and_position(db, admin_user):
    """创建团队 + 岗位 + 候选人"""
    team = Team(name="测试团队", created_by=admin_user.id, manager_user_id=admin_user.id)
    db.add(team)
    db.commit()
    db.refresh(team)

    pos = Position(title="测试岗位", description="测试", created_by=admin_user.id, team_id=team.id)
    db.add(pos)
    db.commit()
    db.refresh(pos)

    tmpfile = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmpfile.write(b"fake pdf content")
    tmpfile.close()

    c = Candidate(
        name="王五",
        resume_file_path=tmpfile.name,
        original_filename="wangwu.pdf",
        position_id=pos.id,
        status="pending",
        job_match_score=80,
        ability_score=75,
        school_level="985档次",
        candidate_priority="高",
        education_json=json.dumps([{"degree": "硕士", "school": "清华大学", "major": "CS"}]),
        work_experience_json=json.dumps([{"company": "腾讯", "position": "工程师"}]),
    )
    db.add(c)
    db.commit()
    db.refresh(c)

    return {"team": team, "position": pos, "candidate": c, "resume_path": tmpfile.name}


@pytest.fixture
def second_position(db, admin_user, team_and_position):
    """同团队第二个岗位"""
    pos2 = Position(
        title="测试岗位2", description="测试2",
        created_by=admin_user.id, team_id=team_and_position["team"].id,
    )
    db.add(pos2)
    db.commit()
    db.refresh(pos2)
    return pos2


# ── 搜索 ──

def test_cross_position_search(admin_client, team_and_position):
    """跨岗位候选人搜索"""
    res = admin_client.get("/api/candidates/search", params={"q": "王五"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    assert any(c["name"] == "王五" for c in data["items"])


def test_cross_position_search_no_result(admin_client, team_and_position):
    """搜索不存在的候选人"""
    res = admin_client.get("/api/candidates/search", params={"q": "不存在的人"})
    assert res.status_code == 200
    assert res.json()["total"] == 0


def test_cross_position_search_empty_query(admin_client):
    """空搜索关键词返回校验错误"""
    res = admin_client.get("/api/candidates/search", params={"q": ""})
    assert res.status_code == 422


# ── 查看标记 ──

def test_mark_viewed(admin_client, team_and_position):
    """标记候选人已查看"""
    cid = team_and_position["candidate"].id
    res = admin_client.post(f"/api/candidates/{cid}/viewed")
    assert res.status_code == 200
    assert "viewed_at" in res.json()


def test_unmark_viewed(admin_client, team_and_position):
    """取消查看标记"""
    cid = team_and_position["candidate"].id
    admin_client.post(f"/api/candidates/{cid}/viewed")
    res = admin_client.delete(f"/api/candidates/{cid}/viewed")
    assert res.status_code == 200


# ── 打分反馈 ──

def test_score_feedback(admin_client, team_and_position):
    """提交打分反馈"""
    cid = team_and_position["candidate"].id
    res = admin_client.put(f"/api/candidates/{cid}/score-feedback",
                           json={"feedback": "too_high"})
    assert res.status_code == 200


def test_score_feedback_invalid(admin_client, team_and_position):
    """无效的反馈值"""
    cid = team_and_position["candidate"].id
    res = admin_client.put(f"/api/candidates/{cid}/score-feedback",
                           json={"feedback": "invalid_value"})
    assert res.status_code in (400, 422)


# ── 跟进历史 ──

def test_follow_ups_empty(admin_client, team_and_position):
    """无跟进记录"""
    cid = team_and_position["candidate"].id
    res = admin_client.get(f"/api/candidates/{cid}/follow-ups")
    assert res.status_code == 200
    assert res.json() == []


def test_follow_ups_after_status_change(admin_client, team_and_position):
    """状态变更后有跟进记录"""
    cid = team_and_position["candidate"].id
    pid = team_and_position["position"].id
    admin_client.put(f"/api/candidates/{cid}/positions/{pid}",
                     json={"status": "approved"})

    res = admin_client.get(f"/api/candidates/{cid}/follow-ups")
    assert res.status_code == 200
    assert len(res.json()) >= 1


# ── 删除候选人 ──

def test_delete_candidate(admin_client, team_and_position, db):
    """删除候选人"""
    cid = team_and_position["candidate"].id
    res = admin_client.delete(f"/api/candidates/{cid}")
    assert res.status_code == 200

    # 验证已删除
    detail = admin_client.get(f"/api/candidates/{cid}")
    assert detail.status_code == 404


# ── 修改候选人姓名 ──

def test_update_candidate_name(admin_client, team_and_position):
    """修改候选人姓名"""
    cid = team_and_position["candidate"].id
    res = admin_client.put(f"/api/candidates/{cid}/name", json={"name": "王六"})
    assert res.status_code == 200

    detail = admin_client.get(f"/api/candidates/{cid}")
    assert detail.json()["name"] == "王六"


# ── 评论 ──

def test_add_comment(admin_client, team_and_position):
    """添加候选人评论"""
    cid = team_and_position["candidate"].id
    res = admin_client.post(f"/api/candidates/{cid}/comments",
                            json={"content": "这位候选人技术面表现不错"})
    assert res.status_code == 200

    # 验证评论出现在跟进历史中
    follow = admin_client.get(f"/api/candidates/{cid}/follow-ups")
    assert any("不错" in f.get("new_value", "") for f in follow.json())


# ── 重复检测 ──

def test_check_duplicates_none(admin_client, team_and_position):
    """单个候选人无重复"""
    pid = team_and_position["position"].id
    res = admin_client.get(f"/api/positions/{pid}/candidates/duplicates")
    assert res.status_code == 200
    data = res.json()
    assert data["duplicates"] == []
    assert data["total_duplicates"] == 0


def test_check_duplicates_found(admin_client, team_and_position, db):
    """同名候选人检测为重复"""
    pid = team_and_position["position"].id
    c2 = Candidate(
        name="王五", resume_file_path="/tmp/dup.pdf",
        original_filename="dup.pdf", position_id=pid, status="pending",
    )
    db.add(c2)
    db.commit()

    res = admin_client.get(f"/api/positions/{pid}/candidates/duplicates")
    assert res.status_code == 200
    assert res.json()["total_duplicates"] >= 1


# ── 跨岗位重复 ──

def test_cross_duplicates(admin_client, team_and_position, second_position, db):
    """跨岗位重复检测"""
    c2 = Candidate(
        name="王五", resume_file_path="/tmp/cross.pdf",
        original_filename="cross.pdf", position_id=second_position.id,
        status="pending",
        education_json=json.dumps([{"degree": "硕士", "school": "清华大学", "major": "CS"}]),
    )
    db.add(c2)
    db.commit()

    res = admin_client.get("/api/candidates/cross-duplicates")
    assert res.status_code == 200
    assert len(res.json()) >= 1


# ── 批量状态更新 ──

def test_batch_update_status(admin_client, team_and_position, db):
    """批量审批候选人"""
    pid = team_and_position["position"].id
    cid = team_and_position["candidate"].id

    # 再创建一个候选人
    c2 = Candidate(
        name="赵六", resume_file_path="/tmp/z.pdf",
        original_filename="z.pdf", position_id=pid, status="pending",
    )
    db.add(c2)
    db.commit()
    db.refresh(c2)

    res = admin_client.post(
        f"/api/positions/{pid}/candidates/batch-status",
        json={"candidate_ids": [cid, c2.id], "status": "approved"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["updated"] >= 2


def test_batch_update_skip_exported(admin_client, team_and_position, db):
    """批量更新跳过已导出的候选人"""
    pid = team_and_position["position"].id
    c = team_and_position["candidate"]
    c.status = "exported"
    db.commit()

    res = admin_client.post(
        f"/api/positions/{pid}/candidates/batch-status",
        json={"candidate_ids": [c.id], "status": "approved"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["updated"] == 0


# ── 简历下载 ──

def test_download_resume_outside_storage(admin_client, team_and_position):
    """简历文件不在存储目录下返回 403"""
    cid = team_and_position["candidate"].id
    res = admin_client.get(f"/api/candidates/{cid}/resume/download")
    # 测试环境中文件在 /tmp 而非 RESUME_STORAGE_PATH，应返回 403
    assert res.status_code == 403
