"""岗位管理 API：创建、列表、编辑、关闭"""

import io
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload, subqueryload
from sqlalchemy import func, or_, select
from database import get_db
from config import settings
from models import User, Position, Candidate, PositionGrant
from dependencies import get_current_user, require_admin
from routers.candidate_router import _check_position_access
from utils.city import extract_city_from_filename
from models import _now_cn

router = APIRouter(prefix="/api/positions", tags=["岗位管理"])

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="position")


def _auto_grant_hr_users(position_id: int, db: Session, granted_by: int = 1):
    """将岗位自动授权给所有 HR 用户（跳过已有授权的）"""
    hr_users = db.query(User).filter(User.role == "hr").all()
    for u in hr_users:
        exists = db.query(PositionGrant).filter(
            PositionGrant.position_id == position_id,
            PositionGrant.user_id == u.id,
        ).first()
        if not exists:
            db.add(PositionGrant(position_id=position_id, user_id=u.id, granted_by=granted_by))
    db.commit()


class PositionCreate(BaseModel):
    title: str
    description: str
    focus_points: str = ""


class PositionUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    focus_points: str | None = None


class GrantedUserInfo(BaseModel):
    user_id: int
    display_name: str


class PositionOut(BaseModel):
    id: int
    title: str
    description: str
    focus_points: str
    created_by: int
    creator_name: str = ""
    updated_by_name: str = ""
    status: str
    created_at: str
    updated_at: str
    pending_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    exported_count: int = 0
    granted_users: list[GrantedUserInfo] = []


@router.get("", response_model=list[PositionOut])
def list_positions(
    status: str = Query("active"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Position).options(
        joinedload(Position.creator),
        joinedload(Position.updater),
    )
    if status != "all":
        query = query.filter(Position.status == status)
    if current_user.role in ("leader", "member", "hr"):
        granted_ids = [g.position_id for g in
                       db.query(PositionGrant.position_id)
                       .filter(PositionGrant.user_id == current_user.id).all()]
        query = query.filter(or_(
            Position.created_by == current_user.id,
            Position.id.in_(granted_ids) if granted_ids else False,
        ))
    positions = query.order_by(Position.created_at.desc()).all()

    if not positions:
        return []

    # 批量查询所有岗位的候选人统计
    pid_list = [p.id for p in positions]
    count_rows = (
        db.query(Candidate.position_id, Candidate.status, func.count(Candidate.id))
        .filter(Candidate.position_id.in_(pid_list))
        .group_by(Candidate.position_id, Candidate.status)
        .all()
    )
    count_map = {}
    for pid, st, cnt in count_rows:
        count_map.setdefault(pid, {})[st] = cnt

    # 批量查询所有授权
    grants = (
        db.query(PositionGrant)
        .options(joinedload(PositionGrant.user))
        .filter(PositionGrant.position_id.in_(pid_list))
        .all()
    )
    grant_map = {}
    for g in grants:
        grant_map.setdefault(g.position_id, []).append(
            GrantedUserInfo(user_id=g.user_id, display_name=g.user.display_name)
        )

    result = []
    for p in positions:
        cm = count_map.get(p.id, {})
        result.append(PositionOut(
            id=p.id, title=p.title, description=p.description,
            focus_points=p.focus_points or "", created_by=p.created_by,
            creator_name=p.creator.display_name if p.creator else "",
            updated_by_name=p.updater.display_name if p.updater else "",
            status=p.status, created_at=p.created_at.isoformat(),
            updated_at=p.updated_at.isoformat(),
            pending_count=cm.get("pending", 0),
            approved_count=cm.get("approved", 0),
            rejected_count=cm.get("rejected", 0),
            exported_count=cm.get("exported", 0),
            granted_users=grant_map.get(p.id, []),
        ))
    return result


@router.post("", response_model=PositionOut)
def create_position(req: PositionCreate, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if current_user.role in ("member", "hr"):
        raise HTTPException(status_code=403, detail="该角色无权创建岗位")
    existing = db.query(Position).filter(Position.title == req.title.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="系统中已存在同名岗位，请更换岗位名称")
    position = Position(title=req.title, description=req.description,
                        focus_points=req.focus_points, created_by=current_user.id)
    db.add(position)
    db.commit()
    db.refresh(position)

    # 自动授权给所有 HR 用户
    _auto_grant_hr_users(position.id, db, granted_by=current_user.id)

    # 回溯匹配：将未分配岗位的历史候选人关联到新岗位并打分
    from services.position_matcher import backfill_unmatched_candidates
    _logger = logging.getLogger("position_matcher")
    def _backfill():
        from database import SessionLocal
        s = SessionLocal()
        try:
            p = s.query(Position).filter(Position.id == position.id).first()
            if p:
                matched = backfill_unmatched_candidates(p, s)
                if matched:
                    _logger.info(f"新岗位「{p.title}」回溯匹配到 {len(matched)} 个候选人")
        except Exception as e:
            _logger.error(f"回溯匹配线程异常: {e}", exc_info=True)
        finally:
            s.close()
    _executor.submit(_backfill)

    return PositionOut(
        id=position.id, title=position.title, description=position.description,
        focus_points=position.focus_points or "", created_by=position.created_by,
        creator_name=current_user.display_name, status=position.status,
        created_at=position.created_at.isoformat(), updated_at=position.updated_at.isoformat(),
    )


def _check_owner_access(position, current_user, db: Session = None):
    """岗位管理权限：仅管理员或岗位创建者可编辑/关闭/删除"""
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")
    if current_user.role == "admin":
        return
    if position.created_by == current_user.id:
        return
    raise HTTPException(status_code=403, detail="无权操作此岗位，仅创建者和管理员可管理岗位")


@router.put("/{position_id}", response_model=PositionOut)
def update_position(position_id: int, req: PositionUpdate, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_owner_access(position, current_user, db)
    if position.status == "closed":
        raise HTTPException(status_code=400, detail="已关闭的岗位不允许编辑")
    if req.title is not None and req.title != position.title:
        raise HTTPException(status_code=400, detail="岗位名称发布后不允许修改")
    if req.description is not None:
        position.description = req.description
    if req.focus_points is not None:
        position.focus_points = req.focus_points
    position.updated_by = current_user.id
    position.updated_at = _now_cn()
    db.commit()
    db.refresh(position)
    return PositionOut(
        id=position.id, title=position.title, description=position.description,
        focus_points=position.focus_points or "", created_by=position.created_by,
        creator_name=position.creator.display_name if position.creator else "",
        updated_by_name=current_user.display_name,
        status=position.status, created_at=position.created_at.isoformat(),
        updated_at=position.updated_at.isoformat(),
    )


@router.delete("/{position_id}")
def close_position(position_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_owner_access(position, current_user, db)
    position.status = "closed"
    position.updated_at = _now_cn()
    db.commit()
    return {"message": "岗位已关闭"}


@router.post("/{position_id}/reopen")
def reopen_position(position_id: int, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_owner_access(position, current_user, db)
    if position.status != "closed":
        raise HTTPException(status_code=400, detail="只有已关闭的岗位才能重新开启")
    position.status = "active"
    position.updated_at = _now_cn()
    db.commit()
    return {"message": "岗位已重新开启"}


@router.delete("/{position_id}/permanent")
def delete_position(position_id: int, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_owner_access(position, current_user, db)
    if position.status != "closed":
        raise HTTPException(status_code=400, detail="只有已关闭的岗位才能删除")
    # 删除该岗位下所有候选人
    db.query(Candidate).filter(Candidate.position_id == position_id).delete()
    db.delete(position)
    db.commit()
    return {"message": "岗位已永久删除"}


# ─── 岗位授权管理（仅管理员） ───


class GrantRequest(BaseModel):
    user_id: int
    level: str = "read"  # read / edit


@router.post("/{position_id}/grants")
def grant_position(position_id: int, req: GrantRequest, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")
    # 权限：管理员或岗位创建者
    if current_user.role != "admin" and position.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="仅管理员或岗位创建者可授权")
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    existing = db.query(PositionGrant).filter(
        PositionGrant.position_id == position_id,
        PositionGrant.user_id == req.user_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该用户已拥有此岗位权限")
    level = req.level if req.level in ("read", "edit") else "read"
    grant = PositionGrant(position_id=position_id, user_id=req.user_id, granted_by=current_user.id, level=level)
    db.add(grant)
    db.commit()
    return {"message": f"已授权「{user.display_name}」访问「{position.title}」"}


@router.delete("/{position_id}/grants/{user_id}")
def revoke_position_grant(position_id: int, user_id: int, db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    position = db.query(Position).filter(Position.id == position_id).first()
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")
    # 权限：管理员或岗位创建者
    if current_user.role != "admin" and position.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="仅管理员或岗位创建者可撤销授权")
    grant = db.query(PositionGrant).filter(
        PositionGrant.position_id == position_id,
        PositionGrant.user_id == user_id,
    ).first()
    if not grant:
        raise HTTPException(status_code=404, detail="授权记录不存在")
    db.delete(grant)
    db.commit()
    return {"message": "已撤销授权"}


# 简历导入
RESUME_EXTENSIONS = {".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png"}


@router.post("/{position_id}/import-resume")
def import_resume(
    position_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """手动导入简历到指定岗位"""
    # 检查岗位是否存在及权限
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_position_access(position, current_user, db)

    if position.status == "closed":
        raise HTTPException(status_code=400, detail="已关闭的岗位不允许导入简历")

    # 检查文件类型
    suffix = Path(file.filename).suffix.lower()
    if suffix not in RESUME_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型，仅支持 {', '.join(RESUME_EXTENSIONS)}")

    # 保存文件
    date_str = datetime.now().strftime("%Y%m%d")
    save_dir = Path(settings.RESUME_STORAGE_PATH) / date_str
    save_dir.mkdir(parents=True, exist_ok=True)

    # 生成唯一文件名
    original_filename = file.filename
    unique_id = uuid.uuid4().hex[:6]
    new_filename = f"{Path(original_filename).stem}_{unique_id}{suffix}"
    file_path = save_dir / new_filename

    # 写入文件
    content = file.file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    # 创建候选人（跳过岗位匹配，直接使用指定岗位）
    expected_city = extract_city_from_filename(original_filename)
    candidate = Candidate(
        name="未知",
        resume_file_path=str(file_path),
        original_filename=original_filename,
        email_subject=f"[手动导入] {original_filename}",
        email_uid=f"import_{unique_id}",
        position_id=position_id,
        expected_city=expected_city,
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)

    # 异步触发AI打分（不阻塞前端响应）
    user_id = current_user.id
    def _do_scoring(cid, uid):
        from database import SessionLocal
        from services.email_fetcher import _trigger_scoring
        db2 = SessionLocal()
        try:
            _trigger_scoring(cid, db2, user_id=uid)
        finally:
            db2.close()

    _executor.submit(_do_scoring, candidate.id, user_id)

    return {
        "message": "简历导入成功",
        "candidate_id": candidate.id,
        "filename": original_filename,
    }
