"""邮件主题-岗位匹配测试"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from models import Position, User
from auth import hash_password
from services.position_matcher import match_position_from_subject


@pytest.fixture
def setup_positions(db):
    user = User(username="matcher_leader", password_hash=hash_password("123"),
                role="leader", display_name="匹配测试Leader")
    db.add(user)
    db.flush()
    positions = [
        Position(title="高级后端工程师", description="后端开发", created_by=user.id),
        Position(title="AI算法工程师", description="AI方向", created_by=user.id),
        Position(title="前端工程师", description="前端开发", created_by=user.id),
    ]
    db.add_all(positions)
    db.commit()
    return positions


def test_exact_match(db, setup_positions):
    result = match_position_from_subject("张三 投递了 高级后端工程师 岗位", db)
    assert result is not None
    assert result.title == "高级后端工程师"


def test_partial_match(db, setup_positions):
    result = match_position_from_subject("简历 - AI算法工程师", db)
    assert result is not None
    assert result.title == "AI算法工程师"


def test_no_match(db, setup_positions):
    result = match_position_from_subject("一封普通邮件", db)
    assert result is None


def test_empty_subject(db, setup_positions):
    result = match_position_from_subject("", db)
    assert result is None


def test_best_match(db, setup_positions):
    """当主题包含多个岗位名时，返回最佳匹配"""
    result = match_position_from_subject("高级后端工程师和前端工程师都投了", db)
    assert result is not None
    # 应返回更长标题（更精确）的岗位
    assert result.title == "高级后端工程师"
