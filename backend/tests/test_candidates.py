"""候选人管理模块测试"""

import json
import os
import tempfile
import pytest
from models import Candidate, Position


@pytest.fixture
def position_obj(db, leader_user):
    """通过数据库直接创建岗位"""
    p = Position(title="AI工程师", description="AI方向研发", focus_points="", created_by=leader_user.id)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@pytest.fixture
def position2_obj(db, leader_user):
    """通过数据库直接创建第二个岗位"""
    p = Position(title="后端工程师", description="后端研发", focus_points="", created_by=leader_user.id)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@pytest.fixture
def candidate_in_position(db, position_obj):
    """创建一个候选人，关联到岗位"""
    tmpfile = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmpfile.write(b"fake pdf content")
    tmpfile.close()

    c = Candidate(
        name="张三", resume_file_path=tmpfile.name,
        original_filename="zhangsan.pdf", email_subject="投递AI工程师",
        position_id=position_obj.id, status="pending",
        job_match_score=85, ability_score=90, school_level="985档次",
        candidate_priority="高", suggestion="推荐",
        education_json=json.dumps([{"degree": "硕士", "school": "浙江大学", "major": "计算机"}]),
        work_experience_json=json.dumps([{"company": "字节跳动", "position": "工程师", "description": "后端开发"}]),
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def test_list_candidates(leader_client, position_obj, candidate_in_position):
    """获取岗位下候选人列表"""
    res = leader_client.get(f"/api/positions/{position_obj.id}/candidates")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    assert data["items"][0]["name"] == "张三"
    assert data["items"][0]["job_match_score"] == 85


def test_list_candidates_filter_status(leader_client, position_obj, candidate_in_position):
    """按状态筛选候选人"""
    res = leader_client.get(f"/api/positions/{position_obj.id}/candidates", params={"status": "pending"})
    assert res.status_code == 200
    assert all(c["status"] == "pending" for c in res.json()["items"])


def test_get_candidate_detail(leader_client, candidate_in_position):
    """获取候选人详情"""
    cid = candidate_in_position.id
    res = leader_client.get(f"/api/candidates/{cid}")
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "张三"


def test_approve_candidate(leader_client, position_obj, candidate_in_position):
    """通过候选人"""
    cid = candidate_in_position.id
    pid = position_obj.id

    res = leader_client.put(f"/api/candidates/{cid}/positions/{pid}", json={"status": "approved"})
    assert res.status_code == 200

    # 验证状态已更新
    detail = leader_client.get(f"/api/positions/{pid}/candidates", params={"status": "approved"}).json()
    approved = [c for c in detail["items"] if c["candidate_id"] == cid]
    assert len(approved) == 1


def test_reject_candidate(leader_client, position_obj, candidate_in_position):
    """淘汰候选人"""
    cid = candidate_in_position.id
    pid = position_obj.id

    res = leader_client.put(f"/api/candidates/{cid}/positions/{pid}", json={"status": "rejected"})
    assert res.status_code == 200

    # 验证状态已更新
    detail = leader_client.get(f"/api/positions/{pid}/candidates", params={"status": "rejected"}).json()
    rejected = [c for c in detail["items"] if c["candidate_id"] == cid]
    assert len(rejected) == 1


def test_update_interviewer(leader_client, position_obj, candidate_in_position):
    """填写面试官信息"""
    cid = candidate_in_position.id
    pid = position_obj.id

    res = leader_client.put(f"/api/candidates/{cid}/positions/{pid}", json={
        "status": "approved",
        "interviewer_round1": "王五",
        "interviewer_round2": "赵六",
        "interviewer_round3": "",
    })
    assert res.status_code == 200

    # 验证
    detail = leader_client.get(f"/api/positions/{pid}/candidates", params={"status": "approved"}).json()
    approved = [c for c in detail["items"] if c["candidate_id"] == cid]
    assert len(approved) == 1
    assert approved[0]["interviewer_round1"] == "王五"
    assert approved[0]["interviewer_round2"] == "赵六"


def test_batch_download(leader_client, candidate_in_position):
    """批量下载简历"""
    cid = candidate_in_position.id
    res = leader_client.post("/api/candidates/batch-download", json={"candidate_ids": [cid]})
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
