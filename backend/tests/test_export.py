"""导出模块测试"""

import tempfile
import pytest
from models import Candidate, Position


@pytest.fixture
def position_with_approved(db, leader_user):
    """创建一个岗位，含一个已通过的候选人"""
    p = Position(title="测试岗位", description="测试用", focus_points="", created_by=leader_user.id)
    db.add(p)
    db.flush()

    tmpfile = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmpfile.write(b"fake pdf")
    tmpfile.close()

    c = Candidate(
        name="李四", resume_file_path=tmpfile.name, original_filename="lisi.pdf",
        position_id=p.id, status="approved",
        job_match_score=80, ability_score=85, school_level="211档次",
        suggestion="推荐",
        interviewer_round1="面试官A", interviewer_round2="面试官B",
    )
    db.add(c)
    db.commit()
    return p.id


@pytest.fixture
def empty_position(db, leader_user):
    """创建一个无候选人的空岗位"""
    p = Position(title="空岗位", description="测试", focus_points="", created_by=leader_user.id)
    db.add(p)
    db.commit()
    return p.id


def test_export_interview_package(leader_client, position_with_approved):
    """导出面试安排包"""
    pid = position_with_approved
    res = leader_client.post(f"/api/export/positions/{pid}/interview-package")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    assert len(res.content) > 0


def test_export_no_approved(leader_client, empty_position):
    """无通过候选人时导出失败"""
    pid = empty_position
    res = leader_client.post(f"/api/export/positions/{pid}/interview-package")
    assert res.status_code == 400
