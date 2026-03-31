"""SQLAlchemy ORM 模型定义"""

from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey,
)
from sqlalchemy.orm import relationship
from database import Base


def _now_cn():
    """返回北京时间（UTC+8）"""
    from datetime import timedelta
    return datetime.now(timezone(timedelta(hours=8)))


# 向后兼容别名（已弃用，新代码请使用 _now_cn）
_utcnow = _now_cn


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)  # admin / leader / member
    display_name = Column(String(50), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    positions = relationship("Position", back_populates="creator", foreign_keys="[Position.created_by]")


class Position(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    focus_points = Column(Text, nullable=True, default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(20), nullable=False, default="active")  # active / closed
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    creator = relationship("User", foreign_keys=[created_by], back_populates="positions")
    updater = relationship("User", foreign_keys=[updated_by])
    candidates = relationship("Candidate", back_populates="position")


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, default="未知")
    resume_file_path = Column(String(500), nullable=False)
    resume_markdown = Column(Text, nullable=True)
    original_filename = Column(String(255), nullable=False)
    email_subject = Column(String(500), nullable=True)
    email_uid = Column(String(100), unique=True, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    # 一个候选人只对应一个岗位
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    position = relationship("Position", back_populates="candidates")

    # 筛选状态与打分字段（原CandidatePosition中的字段）
    status = Column(String(20), nullable=False, default="pending")  # pending / approved / rejected
    job_match_score = Column(Integer, nullable=True)
    job_match_reason = Column(Text, nullable=True)
    ability_score = Column(Integer, nullable=True)
    ability_reason = Column(Text, nullable=True)
    school_level = Column(String(50), nullable=True)
    candidate_priority = Column(String(20), nullable=True)
    suggestion = Column(String(50), nullable=True)
    education_json = Column(Text, nullable=True)
    work_experience_json = Column(Text, nullable=True)
    interviewer_round1 = Column(String(50), nullable=True, default="")
    interviewer_round2 = Column(String(50), nullable=True, default="")
    interviewer_round3 = Column(String(50), nullable=True, default="")
    scored_at = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    viewed_at = Column(DateTime, nullable=True)  # 查看详情时间
    expected_city = Column(String(50), nullable=True)  # 期望城市（从简历文件名提取）
    interview_status = Column(String(30), nullable=True)  # HR面试进度: 待跟进面试/已跟进面试/被其他部门锁定/自定义状态
    interview_status_updated_at = Column(DateTime, nullable=True)  # 面试状态最后更新时间
    hr_remark = Column(Text, nullable=True)  # HR备注
    score_version = Column(String(20), nullable=True)  # prompt版本号，如 "v2.1"
    score_feedback = Column(String(20), nullable=True)  # 人工反馈: accurate / too_high / too_low


class CandidateFollowUp(Base):
    """候选人跟进历史记录"""
    __tablename__ = "candidate_follow_ups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)  # 操作人
    action_type = Column(String(20), nullable=False)  # interview_status / hr_remark / interviewer
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    candidate = relationship("Candidate")
    user = relationship("User")


class PositionGrant(Base):
    """管理员授权岗位给用户"""
    __tablename__ = "position_grants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    level = Column(String(20), nullable=False, default="read", server_default="read")  # read / edit
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    position = relationship("Position")
    user = relationship("User", foreign_keys=[user_id])
    granter = relationship("User", foreign_keys=[granted_by])


class EmailFetchLog(Base):
    __tablename__ = "email_fetch_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email_uid = Column(String(100), nullable=False)
    subject = Column(String(500), nullable=True)
    fetch_time = Column(DateTime, nullable=False, default=_utcnow)
    status = Column(String(20), nullable=False)  # success / failed / no_attachment
    attachment_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)


class Notification(Base):
    """站内通知"""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=True)
    link = Column(String(500), nullable=True)  # 点击跳转链接
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)

    user = relationship("User")
