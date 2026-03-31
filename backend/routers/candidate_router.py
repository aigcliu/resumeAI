"""候选人管理 API：列表、详情、状态更新、简历下载、批量下载"""

import io
import json
import logging
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from config import settings
from database import get_db
from models import User, Position, Candidate, CandidateFollowUp, PositionGrant
from dependencies import get_current_user
from models import _now_cn

router = APIRouter(prefix="/api", tags=["候选人管理"])


class CandidatePreview(BaseModel):
    candidate_id: int
    name: str
    status: str
    job_match_score: int | None = None
    job_match_reason: str | None = None
    ability_score: int | None = None
    ability_reason: str | None = None
    school_level: str | None = None
    candidate_priority: str | None = None
    suggestion: str | None = None
    education: list = []
    work_experience: list = []
    interviewer_round1: str = ""
    interviewer_round2: str = ""
    interviewer_round3: str = ""
    scored_at: str | None = None
    created_at: str = ""
    viewed_at: str | None = None
    expected_city: str | None = None
    interview_status: str | None = None
    hr_remark: str | None = None


class StatusUpdateRequest(BaseModel):
    status: str
    interviewer_round1: str | None = None
    interviewer_round2: str | None = None
    interviewer_round3: str | None = None


class BatchDownloadRequest(BaseModel):
    candidate_ids: list[int]


class HrUpdateRequest(BaseModel):
    interview_status: str | None = None
    hr_remark: str | None = None
    interviewer_round1: str | None = None
    interviewer_round2: str | None = None
    interviewer_round3: str | None = None


class FollowUpItem(BaseModel):
    id: int
    action_type: str
    old_value: str | None = None
    new_value: str | None = None
    created_at: str
    user_name: str = ""


def _parse_json_field(value):
    if not value:
        return []
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return []


def _check_position_access(position, current_user, db=None):
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")
    if current_user.role == "admin":
        return
    if position.created_by == current_user.id:
        return
    # 检查是否被授权
    if db:
        from models import PositionGrant
        grant = db.query(PositionGrant).filter(
            PositionGrant.position_id == position.id,
            PositionGrant.user_id == current_user.id,
        ).first()
        if grant:
            return
    raise HTTPException(status_code=403, detail="无权查看此岗位")


def _build_preview(c: Candidate) -> CandidatePreview:
    return CandidatePreview(
        candidate_id=c.id, name=c.name, status=c.status,
        job_match_score=c.job_match_score, job_match_reason=c.job_match_reason,
        ability_score=c.ability_score, ability_reason=c.ability_reason,
        school_level=c.school_level, candidate_priority=c.candidate_priority,
        suggestion=c.suggestion,
        education=_parse_json_field(c.education_json),
        work_experience=_parse_json_field(c.work_experience_json),
        interviewer_round1=c.interviewer_round1 or "",
        interviewer_round2=c.interviewer_round2 or "",
        interviewer_round3=c.interviewer_round3 or "",
        scored_at=c.scored_at.isoformat() if c.scored_at else None,
        created_at=c.created_at.isoformat(),
        viewed_at=c.viewed_at.isoformat() if c.viewed_at else None,
        expected_city=c.expected_city,
        interview_status=c.interview_status,
        hr_remark=c.hr_remark,
    )


class CandidateListResponse(BaseModel):
    total: int
    items: list[CandidatePreview]


@router.get("/positions/{pid}/candidates", response_model=CandidateListResponse)
def list_candidates(
    pid: int,
    status: str | None = Query(None),
    search: str | None = Query(None),
    school_level: str | None = Query(None),
    sort_by: str = Query("ability_score"),
    sort_order: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    position = db.query(Position).filter(Position.id == pid).first()
    _check_position_access(position, current_user, db)
    query = db.query(Candidate).filter(Candidate.position_id == pid)
    if status:
        query = query.filter(Candidate.status == status)
    if search:
        query = query.filter(Candidate.name.contains(search.strip()))
    if school_level:
        query = query.filter(Candidate.school_level.contains(school_level))
    _ALLOWED_SORT = {"ability_score", "job_match_score", "created_at", "name", "status"}
    sort_col = getattr(Candidate, sort_by) if sort_by in _ALLOWED_SORT else Candidate.ability_score
    if sort_order == "asc":
        query = query.order_by(sort_col.asc())
    else:
        query = query.order_by(sort_col.desc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return CandidateListResponse(total=total, items=[_build_preview(c) for c in rows])


# ─── 跨岗位候选人搜索（必须在 /candidates/{candidate_id} 之前注册） ───


class CrossSearchItem(BaseModel):
    candidate_id: int
    name: str
    position_id: int
    position_title: str = ""
    ability_score: int | None = None
    job_match_score: int | None = None
    school_level: str | None = None
    candidate_priority: str | None = None
    status: str = ""
    created_at: str = ""


class CrossSearchResponse(BaseModel):
    total: int
    items: list[CrossSearchItem]


@router.get("/candidates/search", response_model=CrossSearchResponse)
def cross_position_search(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """跨岗位搜索候选人（按姓名模糊匹配）"""
    query = db.query(Candidate).options(joinedload(Candidate.position))

    # 权限过滤：非管理员只能看自己有权限的岗位
    if current_user.role != "admin":
        granted_ids = [g.position_id for g in
                       db.query(PositionGrant.position_id)
                       .filter(PositionGrant.user_id == current_user.id).all()]
        query = query.filter(or_(
            Candidate.position.has(Position.created_by == current_user.id),
            Candidate.position_id.in_(granted_ids) if granted_ids else False,
        ))

    query = query.filter(Candidate.name.contains(q.strip()))
    total = query.count()
    rows = query.order_by(Candidate.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return CrossSearchResponse(
        total=total,
        items=[CrossSearchItem(
            candidate_id=c.id, name=c.name,
            position_id=c.position_id or 0,
            position_title=c.position.title if c.position else "",
            ability_score=c.ability_score, job_match_score=c.job_match_score,
            school_level=c.school_level, candidate_priority=c.candidate_priority,
            status=c.status, created_at=c.created_at.isoformat(),
        ) for c in rows],
    )


@router.get("/candidates/{candidate_id}")
def get_candidate_detail(candidate_id: int, db: Session = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")
    if current_user.role in ("leader", "member", "hr") and candidate.position:
        _check_position_access(candidate.position, current_user, db)

    pos_info = None
    if candidate.position:
        pos_info = {
            "position_id": candidate.position_id,
            "position_title": candidate.position.title,
        }

    return {
        "candidate_id": candidate.id, "name": candidate.name,
        "resume_markdown": candidate.resume_markdown,
        "original_filename": candidate.original_filename,
        "email": candidate.email_subject,
        "created_at": candidate.created_at.isoformat(),
        "position": pos_info,
        "status": candidate.status,
        "job_match_score": candidate.job_match_score,
        "job_match_reason": candidate.job_match_reason,
        "ability_score": candidate.ability_score,
        "ability_reason": candidate.ability_reason,
        "school_level": candidate.school_level,
        "candidate_priority": candidate.candidate_priority,
        "suggestion": candidate.suggestion,
        "education": _parse_json_field(candidate.education_json),
        "work_experience": _parse_json_field(candidate.work_experience_json),
        "interviewer_round1": candidate.interviewer_round1 or "",
        "interviewer_round2": candidate.interviewer_round2 or "",
        "interviewer_round3": candidate.interviewer_round3 or "",
        "score_version": candidate.score_version,
        "score_feedback": candidate.score_feedback,
    }


@router.post("/candidates/{cid}/viewed")
def mark_candidate_viewed(cid: int, db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    """标记候选人已读（查看详情时调用）"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 检查用户是否有权限访问该候选人
    if candidate.position_id:
        position = db.query(Position).filter(Position.id == candidate.position_id).first()
        _check_position_access(position, current_user, db)

    candidate.viewed_at = _now_cn()
    db.commit()
    return {"message": "已标记为已查看", "viewed_at": candidate.viewed_at.isoformat()}


@router.delete("/candidates/{cid}/viewed")
def unmark_candidate_viewed(cid: int, db: Session = Depends(get_db),
                            current_user: User = Depends(get_current_user)):
    """取消候选人已查看标记"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    if candidate.position_id:
        position = db.query(Position).filter(Position.id == candidate.position_id).first()
        _check_position_access(position, current_user, db)

    candidate.viewed_at = None
    db.commit()
    return {"message": "已取消查看标记"}


class ScoreFeedbackRequest(BaseModel):
    feedback: str  # accurate / too_high / too_low / None(清除)


@router.put("/candidates/{cid}/score-feedback")
def update_score_feedback(
    cid: int,
    req: ScoreFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """提交对AI评分的人工反馈"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    if candidate.position_id:
        position = db.query(Position).filter(Position.id == candidate.position_id).first()
        _check_position_access(position, current_user, db)

    allowed = {"accurate", "too_high", "too_low", None, ""}
    if req.feedback not in allowed:
        raise HTTPException(status_code=400, detail="无效的反馈值")

    candidate.score_feedback = req.feedback or None
    db.commit()
    return {"message": "反馈已保存", "score_feedback": candidate.score_feedback}


@router.put("/candidates/{cid}/hr-update")
def hr_update_candidate(cid: int, req: HrUpdateRequest,
                        db: Session = Depends(get_db),
                        current_user: User = Depends(get_current_user)):
    """HR更新候选人面试进度和备注"""
    if current_user.role not in ("admin", "hr"):
        raise HTTPException(status_code=403, detail="仅HR和管理员可操作")
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 记录跟进历史
    if req.interview_status is not None:
        if len(req.interview_status) > 30:
            raise HTTPException(status_code=400, detail="面试进度不能超过30个字符")
        if candidate.interview_status != req.interview_status:
            # 记录进度变更
            follow_up = CandidateFollowUp(
                candidate_id=cid,
                user_id=current_user.id,
                action_type="interview_status",
                old_value=candidate.interview_status or "",
                new_value=req.interview_status,
            )
            db.add(follow_up)
        candidate.interview_status = req.interview_status
        if req.interview_status is not None:
            from datetime import datetime, timezone, timedelta
            candidate.interview_status_updated_at = datetime.now(timezone(timedelta(hours=8)))

    if req.hr_remark is not None:
        if candidate.hr_remark != req.hr_remark:
            # 记录备注变更
            follow_up = CandidateFollowUp(
                candidate_id=cid,
                user_id=current_user.id,
                action_type="hr_remark",
                old_value=candidate.hr_remark or "",
                new_value=req.hr_remark,
            )
            db.add(follow_up)
        candidate.hr_remark = req.hr_remark

    # 更新面试官
    if req.interviewer_round1 is not None or req.interviewer_round2 is not None or req.interviewer_round3 is not None:
        old_interviewers = f"{candidate.interviewer_round1 or ''}/{candidate.interviewer_round2 or ''}/{candidate.interviewer_round3 or ''}"
        if req.interviewer_round1 is not None:
            candidate.interviewer_round1 = req.interviewer_round1
        if req.interviewer_round2 is not None:
            candidate.interviewer_round2 = req.interviewer_round2
        if req.interviewer_round3 is not None:
            candidate.interviewer_round3 = req.interviewer_round3
        new_interviewers = f"{candidate.interviewer_round1 or ''}/{candidate.interviewer_round2 or ''}/{candidate.interviewer_round3 or ''}"
        if old_interviewers != new_interviewers:
            follow_up = CandidateFollowUp(
                candidate_id=cid,
                user_id=current_user.id,
                action_type="interviewer",
                old_value=old_interviewers,
                new_value=new_interviewers,
            )
            db.add(follow_up)

    db.commit()
    return {"message": "更新成功", "interview_status": candidate.interview_status, "hr_remark": candidate.hr_remark}


@router.put("/candidates/{cid}/positions/{pid}")
def update_candidate_status(cid: int, pid: int, req: StatusUpdateRequest,
                            db: Session = Depends(get_db),
                            current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == pid).first()
    _check_position_access(position, current_user, db)
    candidate = db.query(Candidate).filter(
        Candidate.id == cid, Candidate.position_id == pid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")
    valid_statuses = ("pending", "approved", "rejected", "exported")
    # exported 状态只能重置为 pending
    if candidate.status == "exported" and req.status != "pending":
        raise HTTPException(status_code=400, detail="已发送HR的候选人只能重置为待筛选")
    # 只有approved状态可以变为exported
    if req.status == "exported" and candidate.status != "approved":
        raise HTTPException(status_code=400, detail="只有通过状态的候选人可以发送HR")
    if req.status not in valid_statuses:
        raise HTTPException(status_code=400, detail="状态值无效")

    old_status = candidate.status
    candidate.status = req.status
    # 设置为exported时，初始化面试进度
    if req.status == "exported":
        candidate.interview_status = "待跟进面试"
        candidate.interview_status_updated_at = _now_cn()
    candidate.reviewed_at = _now_cn()
    if req.interviewer_round1 is not None:
        candidate.interviewer_round1 = req.interviewer_round1
    if req.interviewer_round2 is not None:
        candidate.interviewer_round2 = req.interviewer_round2
    if req.interviewer_round3 is not None:
        candidate.interviewer_round3 = req.interviewer_round3

    # 记录状态变更审计
    _STATUS_LABELS = {"pending": "待筛选", "approved": "通过", "rejected": "淘汰", "exported": "已发送HR"}
    if old_status != req.status:
        db.add(CandidateFollowUp(
            candidate_id=cid, user_id=current_user.id,
            action_type="status",
            old_value=_STATUS_LABELS.get(old_status, old_status),
            new_value=_STATUS_LABELS.get(req.status, req.status),
        ))

    db.commit()
    db.refresh(candidate)
    return {"message": "更新成功", "status": candidate.status}


@router.get("/candidates/{candidate_id}/resume/download")
def download_resume(candidate_id: int, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")
    file_path = Path(candidate.resume_file_path).resolve()
    storage_root = Path(settings.RESUME_STORAGE_PATH).resolve()
    if not str(file_path).startswith(str(storage_root)):
        raise HTTPException(status_code=403, detail="文件路径非法")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="简历文件不存在")
    suffix = file_path.suffix.lower()
    media_types = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                   ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
    media_type = media_types.get(suffix, "application/octet-stream")

    def file_iter():
        with open(str(file_path), "rb") as f:
            while True:
                chunk = f.read(8192)
                if not chunk:
                    break
                yield chunk

    filename = _build_download_filename(candidate, suffix)
    encoded_filename = quote(filename)
    return StreamingResponse(file_iter(), media_type=media_type,
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"})


def _build_download_filename(candidate: Candidate, suffix: str) -> str:
    """构造下载文件名：岗位名_地点_姓名.ext"""
    name = candidate.name or "未知"
    pos_title = candidate.position.title if candidate.position else ""
    location = _extract_location(candidate.original_filename or "", candidate.email_subject or "")

    parts = []
    if pos_title:
        parts.append(pos_title)
    if location:
        parts.append(location)
    parts.append(name)

    if parts:
        return "_".join(parts) + suffix
    return candidate.original_filename or f"简历_{candidate.id}{suffix}"


def _extract_location(filename: str, subject: str) -> str:
    """从原始文件名或邮件主题中提取地点"""
    m = re.search(r"【[^_]+_([^_]+?)_\d", filename)
    if m:
        return m.group(1)
    m = re.search(r"【[^_]+_([^_]+?)_\d", subject)
    if m:
        return m.group(1)
    cities = ["北京", "上海", "广州", "深圳", "杭州", "成都", "南京", "武汉", "西安",
              "苏州", "天津", "重庆", "长沙", "郑州", "合肥", "青岛", "厦门", "珠海"]
    text = filename + " " + subject
    for city in cities:
        if city in text:
            return city
    return ""


@router.post("/candidates/batch-download")
def batch_download(req: BatchDownloadRequest, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    if not req.candidate_ids:
        raise HTTPException(status_code=400, detail="请选择候选人")
    candidates = db.query(Candidate).filter(Candidate.id.in_(req.candidate_ids)).all()
    if not candidates:
        raise HTTPException(status_code=404, detail="未找到候选人")

    # 检查每个候选人的岗位权限
    for c in candidates:
        if c.position:
            _check_position_access(c.position, current_user, db)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for c in candidates:
            fp = Path(c.resume_file_path)
            if fp.exists():
                arc_name = _build_download_filename(c, fp.suffix)
                zf.write(str(fp), arc_name)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote('简历批量下载.zip')}"})


@router.get("/candidates/{cid}/follow-ups", response_model=list[FollowUpItem])
def get_candidate_follow_ups(cid: int, db: Session = Depends(get_db),
                              current_user: User = Depends(get_current_user)):
    """获取候选人跟进历史"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 检查权限：admin/hr可查看所有，其他用户需要是岗位创建者或被授权用户
    if current_user.role not in ("admin", "hr"):
        if candidate.position:
            _check_position_access(candidate.position, current_user, db)

    follow_ups = (
        db.query(CandidateFollowUp, User)
        .join(User, CandidateFollowUp.user_id == User.id)
        .filter(CandidateFollowUp.candidate_id == cid)
        .order_by(CandidateFollowUp.created_at.desc())
        .all()
    )

    result = []
    for follow_up, user in follow_ups:
        action_text = ""
        if follow_up.action_type == "interview_status":
            action_text = f"面试进度: {follow_up.old_value} → {follow_up.new_value}"
        elif follow_up.action_type == "hr_remark":
            action_text = f"备注: {follow_up.old_value} → {follow_up.new_value}"
        elif follow_up.action_type == "interviewer":
            action_text = f"面试官: {follow_up.old_value} → {follow_up.new_value}"
        elif follow_up.action_type == "status":
            action_text = f"状态: {follow_up.old_value} → {follow_up.new_value}"

        result.append(FollowUpItem(
            id=follow_up.id,
            action_type=action_text,
            old_value=follow_up.old_value,
            new_value=follow_up.new_value,
            created_at=follow_up.created_at.isoformat(),
            user_name=user.display_name,
        ))
    return result


class CandidateNameUpdate(BaseModel):
    name: str


@router.delete("/candidates/{cid}")
def delete_candidate(
    cid: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除候选人"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 检查权限：仅管理员或岗位创建者可删除
    if current_user.role != "admin":
        if candidate.position and candidate.position.created_by != current_user.id:
            raise HTTPException(status_code=403, detail="无权删除此候选人")

    # 删除关联的跟进记录
    db.query(CandidateFollowUp).filter(CandidateFollowUp.candidate_id == cid).delete()

    # 删除候选人
    db.delete(candidate)
    db.commit()
    return {"message": "候选人已删除"}


@router.put("/candidates/{cid}/name")
def update_candidate_name(
    cid: int,
    req: CandidateNameUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """修改候选人姓名"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 检查权限：仅管理员或岗位创建者可修改
    if current_user.role != "admin":
        if candidate.position and candidate.position.created_by != current_user.id:
            raise HTTPException(status_code=403, detail="无权修改此候选人姓名")

    old_name = candidate.name
    candidate.name = req.name
    db.commit()
    db.refresh(candidate)

    return {"message": "姓名已更新", "name": candidate.name}


@router.post("/candidates/{cid}/rescore")
def rescore_candidate(
    cid: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """重新触发AI打分"""
    candidate = db.query(Candidate).filter(Candidate.id == cid).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    # 检查权限：需要岗位访问权限
    if candidate.position:
        _check_position_access(candidate.position, current_user, db)

    if not candidate.position_id:
        raise HTTPException(status_code=400, detail="候选人未匹配岗位，无法打分")

    # 清除已打分标记，允许重新打分
    candidate.scored_at = None
    db.commit()

    # 触发打分
    try:
        from services.email_fetcher import _trigger_scoring
        _trigger_scoring(cid, db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI打分失败: {str(e)}")

    db.refresh(candidate)
    return {
        "message": "重新打分完成",
        "ability_score": candidate.ability_score,
        "job_match_score": candidate.job_match_score,
    }


_rescore_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rescore")
_rescore_logger = logging.getLogger("batch_rescore")


@router.post("/positions/{pid}/rescore-all")
def rescore_all_candidates(
    pid: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量重新打分：将该岗位所有已打分候选人标记为待打分，后台异步执行（仅管理员）"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可执行批量重新打分")
    position = db.query(Position).filter(Position.id == pid).first()
    _check_position_access(position, current_user, db)

    candidates = db.query(Candidate).filter(
        Candidate.position_id == pid,
        Candidate.scored_at.isnot(None),
    ).all()

    if not candidates:
        return {"message": "没有需要重新打分的候选人", "count": 0}

    cid_list = [c.id for c in candidates]
    count = len(cid_list)

    # 清除 scored_at 标记
    for c in candidates:
        c.scored_at = None
    db.commit()

    # 后台异步打分
    def _batch_rescore(cids):
        from database import SessionLocal
        from services.email_fetcher import _trigger_scoring
        bg_db = SessionLocal()
        success, failed = 0, 0
        try:
            for cid in cids:
                try:
                    _trigger_scoring(cid, bg_db)
                    success += 1
                except Exception as e:
                    _rescore_logger.error("重新打分失败 cid=%d: %s", cid, e)
                    failed += 1
        finally:
            bg_db.close()
        _rescore_logger.info("批量重新打分完成: 成功=%d, 失败=%d", success, failed)

    _rescore_executor.submit(_batch_rescore, cid_list)

    return {"message": f"已提交 {count} 人重新打分，后台处理中", "count": count}


@router.get("/candidates/{candidate_id}/resume/preview")
def preview_resume(candidate_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    """在浏览器中预览简历（仅支持 PDF 和图片）"""
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="候选人不存在")

    if candidate.position:
        _check_position_access(candidate.position, current_user, db)

    file_path = Path(candidate.resume_file_path).resolve()
    storage_root = Path(settings.RESUME_STORAGE_PATH).resolve()
    if not str(file_path).startswith(str(storage_root)):
        raise HTTPException(status_code=403, detail="文件路径非法")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="简历文件不存在")

    suffix = file_path.suffix.lower()
    preview_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png",
    }
    media_type = preview_types.get(suffix)
    if not media_type:
        raise HTTPException(status_code=400, detail="该文件类型不支持在线预览，请下载查看")

    def file_iter():
        with open(str(file_path), "rb") as f:
            while True:
                chunk = f.read(8192)
                if not chunk:
                    break
                yield chunk

    filename = candidate.original_filename or f"resume{suffix}"
    encoded_filename = quote(filename)
    return StreamingResponse(
        file_iter(),
        media_type=media_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded_filename}"},
    )




# ─── 重复简历检测 ───


@router.get("/positions/{pid}/candidates/duplicates")
def check_duplicates(
    pid: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """检测该岗位下可能重复的候选人（同名）"""
    position = db.query(Position).filter(Position.id == pid).first()
    _check_position_access(position, current_user, db)

    candidates = db.query(Candidate).filter(Candidate.position_id == pid).all()
    name_groups = {}
    for c in candidates:
        name = (c.name or "").strip()
        if name and name != "未知":
            name_groups.setdefault(name, []).append(c)

    duplicates = []
    for name, group in name_groups.items():
        if len(group) > 1:
            duplicates.append({
                "name": name,
                "count": len(group),
                "candidates": [{
                    "candidate_id": c.id,
                    "original_filename": c.original_filename,
                    "ability_score": c.ability_score,
                    "created_at": c.created_at.isoformat(),
                } for c in group],
            })

    return {"duplicates": duplicates, "total_duplicates": len(duplicates)}
