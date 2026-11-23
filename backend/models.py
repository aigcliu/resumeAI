"""SQLAlchemy ORM 模型定义"""

from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, UniqueConstraint,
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
    role = Column(String(20), nullable=False)  # admin / manager / leader / member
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
    status = Column(String(20), nullable=False, default="active", index=True)  # active / closed
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=True, index=True)
    direction_id = Column(Integer, ForeignKey("directions.id"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    creator = relationship("User", foreign_keys=[created_by], back_populates="positions")
    updater = relationship("User", foreign_keys=[updated_by])
    candidates = relationship("Candidate", back_populates="position")
    team = relationship("Team", back_populates="positions")
    direction = relationship("Direction", back_populates="positions")


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, default="未知", index=True)
    candidate_no = Column(String(50), nullable=True, index=True)  # 校招简历编号（如 C03165544），全局唯一
    # 疑似重复投递指向的候选人ID（同手机号/邮箱，或姓名+学校兜底判定）；仍照常打分，但列表默认不展示
    duplicate_of_id = Column(Integer, ForeignKey("candidates.id"), nullable=True, index=True)
    phone = Column(String(20), nullable=True, index=True)  # 从简历文本提取的手机号，用于查重
    email = Column(String(100), nullable=True, index=True)  # 从简历文本提取的邮箱，用于查重
    resume_file_path = Column(String(500), nullable=False)
    resume_markdown = Column(Text, nullable=True)
    original_filename = Column(String(255), nullable=False)
    email_subject = Column(String(500), nullable=True)
    email_uid = Column(String(100), unique=True, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow, index=True)

    # 一个候选人只对应一个岗位
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=True, index=True)
    position = relationship("Position", back_populates="candidates")

    # 筛选状态与打分字段（原CandidatePosition中的字段）
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending / approved / rejected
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
    interview_status = Column(String(30), nullable=True, index=True)  # HR面试进度: 待跟进面试/已跟进面试/被其他部门锁定/自定义状态
    interview_status_updated_at = Column(DateTime, nullable=True)  # 面试状态最后更新时间
    hr_remark = Column(Text, nullable=True)  # HR备注
    score_version = Column(String(20), nullable=True)  # prompt版本号，如 "v2.1"
    score_feedback = Column(String(20), nullable=True)  # 人工反馈: accurate / too_high / too_low


class CandidateFollowUp(Base):
    """候选人跟进历史记录"""
    __tablename__ = "candidate_follow_ups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)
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
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    level = Column(String(20), nullable=False, default="read", server_default="read")  # read / edit
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    position = relationship("Position")
    user = relationship("User", foreign_keys=[user_id])
    granter = relationship("User", foreign_keys=[granted_by])


class HRPermission(Base):
    """团队级 HR 权限（leader/member 需手动授予；admin/manager 自动具备无需记录）"""
    __tablename__ = "hr_permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)

    __table_args__ = (UniqueConstraint("user_id", "team_id", name="uq_hr_permission"),)

    user = relationship("User", foreign_keys=[user_id])
    team = relationship("Team")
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
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=True)
    link = Column(String(500), nullable=True)  # 点击跳转链接
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)

    user = relationship("User")


# ─── v2.0 组织架构模型 ───


class CandidateTransfer(Base):
    """候选人岗位流转记录"""
    __tablename__ = "candidate_transfers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False)
    from_position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    to_position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    to_manager_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    to_team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)
    status = Column(String(20), nullable=False, default="completed")  # completed / pending
    remark = Column(Text, nullable=True)
    transferred_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now_cn)
    assigned_at = Column(DateTime, nullable=True)

    candidate = relationship("Candidate", foreign_keys=[candidate_id])
    from_position = relationship("Position", foreign_keys=[from_position_id])
    to_position = relationship("Position", foreign_keys=[to_position_id])
    target_manager = relationship("User", foreign_keys=[to_manager_id])
    operator = relationship("User", foreign_keys=[transferred_by])


class Team(Base):
    """团队（第一级组织）"""
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    manager_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="active")  # active / archived
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)
    updated_at = Column(DateTime, nullable=False, default=_now_cn, onupdate=_now_cn)

    manager = relationship("User", foreign_keys=[manager_user_id])
    creator = relationship("User", foreign_keys=[created_by])
    directions = relationship("Direction", back_populates="team")
    positions = relationship("Position", back_populates="team")


class Direction(Base):
    """子方向（第二级组织），一个方向可有多个负责人（通过 OrgMembership role='lead'）"""
    __tablename__ = "directions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    status = Column(String(20), nullable=False, default="active")  # active / archived
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)
    updated_at = Column(DateTime, nullable=False, default=_now_cn, onupdate=_now_cn)

    __table_args__ = (UniqueConstraint("name", "team_id", name="uq_direction_name_team"),)

    team = relationship("Team", back_populates="directions")
    creator = relationship("User", foreign_keys=[created_by])
    positions = relationship("Position", back_populates="direction")


class OrgMembership(Base):
    """组织成员关系（团队/方向的成员及负责人）"""
    __tablename__ = "org_memberships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    org_type = Column(String(20), nullable=False)  # team / direction
    org_id = Column(Integer, nullable=False)
    role = Column(String(20), nullable=False, default="member")  # lead / member
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now_cn)

    __table_args__ = (UniqueConstraint("user_id", "org_type", "org_id", name="uq_org_membership"),)

    user = relationship("User", foreign_keys=[user_id])
    creator = relationship("User", foreign_keys=[created_by])
