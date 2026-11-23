"""岗位管理 API：创建、列表、编辑、关闭"""

import io
import logging
import re
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload, subqueryload
from sqlalchemy import func, select
from database import get_db
from config import settings
from models import User, Position, Candidate, PositionGrant, Direction, Team, OrgMembership
from dependencies import get_current_user, require_admin, check_position_permission, get_user_scope
from routers.candidate_router import _check_position_access
from utils.city import extract_city_from_filename, extract_candidate_no_from_filename
from models import _now_cn

router = APIRouter(prefix="/api/positions", tags=["岗位管理"])

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="position")


class PositionCreate(BaseModel):
    title: str
    description: str
    focus_points: str = ""
    team_id: int | None = None       # 岗位归属团队
    direction_id: int | None = None  # 岗位归属方向（可选）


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
    team_id: int | None = None
    team_name: str = ""
    direction_id: int | None = None
    direction_name: str = ""
    created_at: str
    updated_at: str
    pending_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    exported_count: int = 0
    granted_users: list[GrantedUserInfo] = []
    is_readonly: bool = False  # 当前用户对该岗位是否只读


@router.get("", response_model=list[PositionOut])
def list_positions(
    status: str = Query("active"),
    team_id: int | None = Query(None),
    direction_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Position).options(
        joinedload(Position.creator),
        joinedload(Position.updater),
        joinedload(Position.team),
        joinedload(Position.direction),
    )
    if status != "all":
        query = query.filter(Position.status == status)
    if team_id:
        query = query.filter(Position.team_id == team_id)
    if direction_id:
        query = query.filter(Position.direction_id == direction_id)

    # 按角色过滤可见岗位
    if current_user.role == "manager":
        # manager 看本团队所有岗位 + 被单独授权的岗位
        managed_team_ids = [t.id for t in db.query(Team).filter(Team.manager_user_id == current_user.id).all()]
        granted_pids = [g[0] for g in db.query(PositionGrant.position_id).filter(
            PositionGrant.user_id == current_user.id).all()]
        from sqlalchemy import or_
        conditions = []
        if managed_team_ids:
            conditions.append(Position.team_id.in_(managed_team_ids))
        if granted_pids:
            conditions.append(Position.id.in_(granted_pids))
        if conditions:
            query = query.filter(or_(*conditions))
        else:
            return []
    elif current_user.role in ("leader", "member"):
        scope = get_user_scope(current_user, db)
        visible_ids = list(set(scope.position_ids + scope.readonly_position_ids))
        if visible_ids:
            query = query.filter(Position.id.in_(visible_ids))
        else:
            return []
    # admin: no filter
    positions = query.order_by(Position.created_at.desc()).all()

    if not positions:
        return []

    # 批量查询所有岗位的候选人统计（含未打分候选人，与候选人列表保持一致；排除疑似重复投递）
    pid_list = [p.id for p in positions]
    count_rows = (
        db.query(Candidate.position_id, Candidate.status, func.count(Candidate.id))
        .filter(Candidate.position_id.in_(pid_list), Candidate.duplicate_of_id.is_(None))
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

    # 计算只读岗位集合
    readonly_pids = set()
    if current_user.role == "manager":
        # manager 被单独授权但不属于本团队的岗位为只读
        managed_team_ids_set = set(managed_team_ids) if managed_team_ids else set()
        for p in positions:
            if p.team_id not in managed_team_ids_set:
                readonly_pids.add(p.id)
    elif current_user.role in ("member",):
        # member 所有岗位都是只读
        readonly_pids = set(p.id for p in positions)
    elif current_user.role == "leader":
        scope = get_user_scope(current_user, db)
        full_pids = set(scope.position_ids)
        for p in positions:
            if p.id not in full_pids:
                readonly_pids.add(p.id)

    result = []
    for p in positions:
        cm = count_map.get(p.id, {})
        result.append(PositionOut(
            id=p.id, title=p.title, description=p.description,
            focus_points=p.focus_points or "", created_by=p.created_by,
            creator_name=p.creator.display_name if p.creator else "",
            updated_by_name=p.updater.display_name if p.updater else "",
            status=p.status,
            team_id=p.team_id,
            team_name=p.team.name if p.team else "",
            direction_id=p.direction_id,
            direction_name=p.direction.name if p.direction else "",
            created_at=p.created_at.isoformat(),
            updated_at=p.updated_at.isoformat(),
            pending_count=cm.get("pending", 0),
            approved_count=cm.get("approved", 0),
            rejected_count=cm.get("rejected", 0),
            exported_count=cm.get("exported", 0),
            granted_users=grant_map.get(p.id, []),
            is_readonly=p.id in readonly_pids,
        ))
    return result


@router.post("", response_model=PositionOut)
def create_position(req: PositionCreate, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if current_user.role in ("member",):
        raise HTTPException(status_code=403, detail="该角色无权创建岗位")

    # 确定 team_id：可通过 team_id 直接指定，或通过 direction_id 推导
    resolved_team_id = req.team_id
    direction = None

    if req.direction_id:
        direction = db.query(Direction).filter(Direction.id == req.direction_id, Direction.status == "active").first()
        if not direction:
            raise HTTPException(status_code=404, detail="指定的方向不存在或已归档")
        if resolved_team_id and resolved_team_id != direction.team_id:
            raise HTTPException(status_code=400, detail="team_id 与 direction 所属团队不一致")
        resolved_team_id = direction.team_id

    # leader 自动归属所在团队，提前处理
    if current_user.role == "leader":
        membership = db.query(OrgMembership).filter(
            OrgMembership.user_id == current_user.id,
            OrgMembership.org_type == "direction",
            OrgMembership.role == "lead",
        ).first()
        if not membership:
            raise HTTPException(status_code=403, detail="您尚未被分配到任何方向，无法创建岗位")
        leader_dir = db.query(Direction).filter(Direction.id == membership.org_id).first()
        if not leader_dir:
            raise HTTPException(status_code=403, detail="所属方向不存在")
        resolved_team_id = leader_dir.team_id

    if not resolved_team_id:
        # admin 不指定团队时允许（兼容旧逻辑），其他角色必须指定
        if current_user.role != "admin":
            raise HTTPException(status_code=400, detail="请指定岗位归属团队 (team_id)")

    # 权限：admin 任意团队，manager 本团队
    if current_user.role == "manager":
        team = db.query(Team).filter(Team.id == resolved_team_id, Team.manager_user_id == current_user.id).first()
        if not team:
            raise HTTPException(status_code=403, detail="只能在本团队下创建岗位")

    existing = db.query(Position).filter(Position.title == req.title.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="系统中已存在同名岗位，请更换岗位名称")
    position = Position(
        title=req.title, description=req.description,
        focus_points=req.focus_points, created_by=current_user.id,
        direction_id=req.direction_id, team_id=resolved_team_id,
    )
    db.add(position)
    db.commit()
    db.refresh(position)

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

    # 获取 team_name
    _team_name = ""
    if direction and direction.team:
        _team_name = direction.team.name
    elif resolved_team_id:
        _t = db.query(Team).filter(Team.id == resolved_team_id).first()
        if _t:
            _team_name = _t.name

    return PositionOut(
        id=position.id, title=position.title, description=position.description,
        focus_points=position.focus_points or "", created_by=position.created_by,
        creator_name=current_user.display_name, status=position.status,
        team_id=position.team_id,
        team_name=_team_name,
        direction_id=position.direction_id,
        direction_name=direction.name if direction else "",
        created_at=position.created_at.isoformat(), updated_at=position.updated_at.isoformat(),
    )


def _check_owner_access(position, current_user, db: Session = None):
    """岗位管理权限：管理员、团队经理（本团队）、岗位创建者可编辑/关闭/删除"""
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")
    if current_user.role == "admin":
        return
    if current_user.role == "manager" and db:
        team = db.query(Team).filter(
            Team.manager_user_id == current_user.id,
            Team.id == position.team_id,
        ).first()
        if team:
            return
    if position.created_by == current_user.id:
        return
    raise HTTPException(status_code=403, detail="无权操作此岗位，仅创建者、团队经理和管理员可管理岗位")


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
        status=position.status,
        team_id=position.team_id,
        team_name=position.team.name if position.team else "",
        direction_id=position.direction_id,
        direction_name=position.direction.name if position.direction else "",
        created_at=position.created_at.isoformat(),
        updated_at=position.updated_at.isoformat(),
    )


class PositionBatchMove(BaseModel):
    position_ids: list[int]
    target_team_id: int


@router.post("/batch-move")
def batch_move_positions(
    req: PositionBatchMove,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量移动岗位到目标团队（仅 admin 可操作）"""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可批量移动岗位")

    target_team = db.query(Team).filter(Team.id == req.target_team_id, Team.status == "active").first()
    if not target_team:
        raise HTTPException(status_code=404, detail="目标团队不存在或已归档")

    positions = db.query(Position).filter(Position.id.in_(req.position_ids)).all()
    if not positions:
        raise HTTPException(status_code=400, detail="未找到任何岗位")

    moved = 0
    for pos in positions:
        pos.team_id = req.target_team_id
        pos.direction_id = None  # 岗位只到团队层级
        moved += 1

    db.commit()
    return {"message": f"已将 {moved} 个岗位移动到「{target_team.name}」"}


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
    # 权限：使用 check_position_permission 检查 grant 权限
    check_position_permission(current_user, position, db, action="grant")

    # Leader 通过被授权岗位再授权时，只能授权给同团队的用户
    if current_user.role == "leader":
        target_user = db.query(User).filter(User.id == req.user_id).first()
        if not target_user:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 检查目标用户是否在该岗位所属团队中
        is_in_team = db.query(OrgMembership).filter(
            OrgMembership.user_id == req.user_id,
            OrgMembership.org_type == "team",
            OrgMembership.org_id == position.team_id,
        ).first()
        if not is_in_team:
            raise HTTPException(status_code=403, detail="只能授权给该岗位所属团队的用户")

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
    # 权限：使用 check_position_permission 检查 grant 权限
    check_position_permission(current_user, position, db, action="grant")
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
ARCHIVE_EXTENSIONS = {".zip"}
MAX_RESUME_SIZE = 10 * 1024 * 1024  # 单份简历大小上限 10MB


def _decode_zip_name(info: zipfile.ZipInfo) -> str:
    """还原压缩包内的中文文件名（未标记 UTF-8 时 zipfile 按 cp437 解码，需转回 GBK/UTF-8）"""
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode("cp437", errors="replace")
    for enc in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return info.filename


def _save_and_create_candidate(db, position_id: int, original_filename: str,
                               content: bytes, save_dir: Path):
    """保存简历文件并创建候选人，返回 (candidate, 跳过原因)；成功时原因为 None"""
    suffix = Path(original_filename).suffix.lower()
    if suffix not in RESUME_EXTENSIONS:
        return None, f"不支持的文件类型 {suffix or '(无扩展名)'}"
    if not content:
        return None, "文件为空"
    if len(content) > MAX_RESUME_SIZE:
        return None, "文件超过 10MB"

    # 校招简历编号全局唯一，已存在则跳过（同一事务内已导入的也会被查到，可拦压缩包内重复）
    candidate_no = extract_candidate_no_from_filename(original_filename)
    if candidate_no:
        dup = db.query(Candidate).filter(Candidate.candidate_no == candidate_no).first()
        if dup:
            dup_pos = dup.position.title if dup.position else "未分配岗位"
            return None, f"编号 {candidate_no} 的简历已存在（候选人：{dup.name}，岗位：{dup_pos}）"

    unique_id = uuid.uuid4().hex[:6]
    file_path = save_dir / f"{Path(original_filename).stem}_{unique_id}{suffix}"
    with open(file_path, "wb") as f:
        f.write(content)

    candidate = Candidate(
        name="未知",
        candidate_no=candidate_no or None,
        resume_file_path=str(file_path),
        original_filename=original_filename,
        email_subject=f"[手动导入] {original_filename}",
        email_uid=f"import_{unique_id}",
        position_id=position_id,
        expected_city=extract_city_from_filename(original_filename),
    )
    db.add(candidate)
    db.flush()
    return candidate, None


def _extract_archive_entries(raw: bytes) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """解压 zip，返回 ([(文件名, 内容)], 跳过明细)。压缩包内简历数量不限"""
    entries: list[tuple[str, bytes]] = []
    skipped: list[dict] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                full_name = _decode_zip_name(info)
                if "__MACOSX" in full_name:
                    continue
                # 只取文件名部分，避免压缩包内的目录穿越
                name = Path(full_name.replace("\\", "/")).name
                if not name or name.startswith("."):
                    continue
                if Path(name).suffix.lower() not in RESUME_EXTENSIONS:
                    skipped.append({"filename": name, "reason": "不支持的文件类型"})
                    continue
                entries.append((name, zf.read(info)))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="压缩包已损坏或不是有效的 zip 文件")
    return entries, skipped


@router.post("/{position_id}/import-resume")
def import_resume(
    position_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """手动导入简历到指定岗位，支持单份简历或 zip 压缩包（压缩包自动解压逐份解析）"""
    # 检查岗位是否存在及权限
    position = db.query(Position).filter(Position.id == position_id).first()
    _check_position_access(position, current_user, db)

    if position.status == "closed":
        raise HTTPException(status_code=400, detail="已关闭的岗位不允许导入简历")

    # 检查文件类型
    suffix = Path(file.filename).suffix.lower()
    if suffix not in RESUME_EXTENSIONS | ARCHIVE_EXTENSIONS:
        allowed = ', '.join(sorted(RESUME_EXTENSIONS | ARCHIVE_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"不支持的文件类型，仅支持 {allowed}")

    date_str = datetime.now().strftime("%Y%m%d")
    save_dir = Path(settings.RESUME_STORAGE_PATH) / date_str
    save_dir.mkdir(parents=True, exist_ok=True)

    raw = file.file.read()
    is_archive = suffix in ARCHIVE_EXTENSIONS
    if is_archive:
        entries, skipped = _extract_archive_entries(raw)
        if not entries:
            raise HTTPException(status_code=400, detail="压缩包内没有可导入的简历文件")
    else:
        entries, skipped = [(file.filename, raw)], []

    imported_ids: list[int] = []
    for fname, content in entries:
        candidate, reason = _save_and_create_candidate(db, position_id, fname, content, save_dir)
        if candidate is None:
            # 单份上传时直接报错，便于前端提示；压缩包内则记录跳过、继续处理其余简历
            if not is_archive:
                raise HTTPException(status_code=400, detail=reason)
            skipped.append({"filename": fname, "reason": reason})
            continue
        imported_ids.append(candidate.id)
    db.commit()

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

    for cid in imported_ids:
        _executor.submit(_do_scoring, cid, user_id)

    msg = f"成功导入 {len(imported_ids)} 份简历"
    if skipped:
        msg += f"，跳过 {len(skipped)} 份"
    return {
        "message": msg,
        "imported": len(imported_ids),
        "candidate_ids": imported_ids,
        "skipped": skipped,
        "filename": file.filename,
    }
