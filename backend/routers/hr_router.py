"""HR 面试管理 API：看板统计 + 跨岗位候选人列表"""

import io
import json
import logging
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, select, or_
from openpyxl import load_workbook
from database import get_db
from models import User, Position, Candidate, PositionGrant, CandidateFollowUp, Team, OrgMembership, Direction
from dependencies import get_current_user, require_hr, get_hr_positions, get_user_hr_team_ids

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/hr", tags=["HR面试管理"])

_TZ_CN = timezone(timedelta(hours=8))


class HrStats(BaseModel):
    total_pending: int = 0       # 总览-待跟进面试
    total_scheduled: int = 0     # 总览-已跟进面试
    total_locked: int = 0        # 总览-被其他部门锁定
    today_pending: int = 0       # 今日-待跟进面试
    today_scheduled: int = 0     # 今日-已跟进面试
    today_locked: int = 0         # 今日-被其他部门锁定
    other_statuses: dict[str, int] = {}    # 其他自定义状态 -> 人数
    today_other_statuses: dict[str, int] = {}  # 今日其他自定义状态 -> 人数


class HrCandidateItem(BaseModel):
    candidate_id: int
    name: str
    education: list = []
    work_experience: list = []
    expected_city: str | None = None
    position_id: int = 0
    position_title: str = ""
    interviewer_round1: str = ""
    interviewer_round2: str = ""
    interviewer_round3: str = ""
    team_manager: str = ""       # 岗位所属团队的经理
    interview_status: str | None = None
    interview_status_updated_at: str | None = None  # 面试状态更新时间
    hr_remark: str | None = None
    reviewed_at: str | None = None  # 导出时间
    updated_at: str | None = None  # 最近更新时间


class HrPositionDetail(BaseModel):
    id: int
    title: str
    description: str
    creator_name: str = ""
    status: str = ""


def _parse_json(val):
    if not val:
        return []
    try:
        return json.loads(val)
    except (json.JSONDecodeError, TypeError):
        return []


def _apply_position_filter(query, pos_ids):
    """对查询应用岗位过滤，pos_ids=None 表示 admin 不过滤"""
    if pos_ids is None:
        return query
    return query.filter(Candidate.position_id.in_(pos_ids))


def _get_filtered_hr_positions(db: Session, user: User, team_id: int | None) -> list[int] | None:
    """获取 HR 有权限的岗位 ID，支持按 team_id 进一步过滤"""
    hr_team_ids = get_user_hr_team_ids(db, user)
    if hr_team_ids is not None and team_id:
        if team_id not in hr_team_ids:
            return []  # 无权访问该团队
        hr_team_ids = [team_id]
    elif hr_team_ids is None and team_id:
        hr_team_ids = [team_id]  # admin 按 team_id 过滤

    if hr_team_ids is None:
        return None  # admin 全部
    if not hr_team_ids:
        return []
    pids = [p[0] for p in db.query(Position.id).filter(Position.team_id.in_(hr_team_ids)).all()]
    return pids


class HrTeamItem(BaseModel):
    id: int
    name: str


class HrPositionItem(BaseModel):
    id: int
    title: str


@router.get("/teams", response_model=list[HrTeamItem])
def hr_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """获取当前用户有 HR 权限的团队列表"""
    team_ids = get_user_hr_team_ids(db, current_user)
    if team_ids is None:
        # admin: 返回所有活跃团队
        teams = db.query(Team).filter(Team.status == "active").order_by(Team.name).all()
    else:
        if not team_ids:
            return []
        teams = db.query(Team).filter(Team.id.in_(team_ids), Team.status == "active").order_by(Team.name).all()
    return [HrTeamItem(id=t.id, name=t.name) for t in teams]


@router.get("/positions", response_model=list[HrPositionItem])
def hr_positions(
    team_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """HR 获取有权访问的岗位列表"""
    pos_ids = _get_filtered_hr_positions(db, current_user, team_id)

    query = db.query(Position)
    if pos_ids is not None:
        if not pos_ids:
            return []
        query = query.filter(Position.id.in_(pos_ids))

    positions = query.order_by(Position.created_at.desc()).all()
    return [HrPositionItem(id=p.id, title=p.title) for p in positions]


@router.get("/statuses", response_model=list[str])
def hr_statuses(
    team_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """获取所有候选人的不同面试状态值（含自定义状态）"""
    pos_ids = _get_filtered_hr_positions(db, current_user, team_id)

    query = db.query(Candidate.interview_status).filter(
        Candidate.status == "exported",
        Candidate.interview_status.isnot(None),
        Candidate.interview_status != "",
    )
    query = _apply_position_filter(query, pos_ids)
    rows = query.distinct().all()

    builtin = ["待跟进面试", "已跟进面试", "被其他部门锁定"]
    custom = sorted(set(r[0] for r in rows if r[0] and r[0] not in builtin))
    return builtin + custom


@router.get("/dashboard", response_model=HrStats)
def hr_dashboard(
    team_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    pos_ids = _get_filtered_hr_positions(db, current_user, team_id)
    if pos_ids is not None and not pos_ids:
        return HrStats()

    # 缓存查找
    from utils.cache import get_hr_dashboard, set_hr_dashboard
    cache_key = (tuple(sorted(pos_ids)) if pos_ids else None, team_id)
    cached = get_hr_dashboard(cache_key)
    if cached is not None:
        return cached

    # SQL 聚合统计（避免全量加载到内存）
    base_q = db.query(Candidate).filter(Candidate.status == "exported")
    base_q = _apply_position_filter(base_q, pos_ids)

    today_start = datetime.now(_TZ_CN).replace(hour=0, minute=0, second=0, microsecond=0)

    # 按 interview_status 分组统计总量
    status_counts = (
        db.query(
            Candidate.interview_status,
            func.count(Candidate.id),
        )
        .filter(Candidate.status == "exported")
    )
    status_counts = _apply_position_filter(status_counts, pos_ids)
    status_rows = status_counts.group_by(Candidate.interview_status).all()

    # 按 interview_status 分组统计今日
    # 今日 = 面试状态今天更新过 OR 今天被发送给HR（reviewed_at）
    today_counts = (
        db.query(
            Candidate.interview_status,
            func.count(Candidate.id),
        )
        .filter(
            Candidate.status == "exported",
            or_(
                Candidate.interview_status_updated_at >= today_start,
                Candidate.reviewed_at >= today_start,
            ),
        )
    )
    today_counts = _apply_position_filter(today_counts, pos_ids)
    today_rows = today_counts.group_by(Candidate.interview_status).all()

    _BUILTIN = {"待跟进面试", "已跟进面试", "被其他部门锁定"}

    stats = HrStats()
    for s, cnt in status_rows:
        s = s or "待跟进面试"
        if s == "待跟进面试":
            stats.total_pending += cnt
        elif s == "已跟进面试":
            stats.total_scheduled += cnt
        elif s == "被其他部门锁定":
            stats.total_locked += cnt
        else:
            stats.other_statuses[s] = stats.other_statuses.get(s, 0) + cnt

    for s, cnt in today_rows:
        s = s or "待跟进面试"
        if s == "待跟进面试":
            stats.today_pending += cnt
        elif s == "已跟进面试":
            stats.today_scheduled += cnt
        elif s == "被其他部门锁定":
            stats.today_locked += cnt
        else:
            stats.today_other_statuses[s] = stats.today_other_statuses.get(s, 0) + cnt

    set_hr_dashboard(cache_key, stats)
    return stats


class HrCandidateListResponse(BaseModel):
    total: int
    items: list[HrCandidateItem]
    cities: list[str] = []


@router.get("/candidates", response_model=HrCandidateListResponse)
def hr_candidates(
    interview_status: str | None = Query(None),
    search: str | None = Query(None),
    position_id: int | None = Query(None),
    city: str | None = Query(None),
    team_id: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    pos_ids = _get_filtered_hr_positions(db, current_user, team_id)
    if pos_ids is not None and not pos_ids:
        return HrCandidateListResponse(total=0, items=[])

    # 子查询：每个候选人的最新跟进时间
    latest_follow_sub = (
        select(
            CandidateFollowUp.candidate_id,
            func.max(CandidateFollowUp.created_at).label("latest_follow_at")
        )
        .group_by(CandidateFollowUp.candidate_id)
        .subquery()
    )

    query = (
        db.query(Candidate, latest_follow_sub.c.latest_follow_at)
        .outerjoin(latest_follow_sub, Candidate.id == latest_follow_sub.c.candidate_id)
        .options(
            joinedload(Candidate.position)
            .joinedload(Position.creator),
            joinedload(Candidate.position)
            .joinedload(Position.team)
            .joinedload(Team.manager),
        )
        .filter(Candidate.status == "exported")
    )
    query = _apply_position_filter(query, pos_ids)

    if interview_status:
        if interview_status == "待跟进面试":
            # NULL 也算"待跟进面试"
            query = query.filter(
                (Candidate.interview_status == interview_status) |
                (Candidate.interview_status.is_(None))
            )
        else:
            query = query.filter(Candidate.interview_status == interview_status)
    if search:
        query = query.filter(Candidate.name.contains(search.strip()))
    if position_id:
        query = query.filter(Candidate.position_id == position_id)
    if city:
        query = query.filter(Candidate.expected_city == city)

    total = query.count()
    rows = query.order_by(Candidate.reviewed_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for c, latest_follow_at in rows:
        pos = c.position
        updated_at = latest_follow_at.isoformat() if latest_follow_at else None

        result.append(HrCandidateItem(
            candidate_id=c.id,
            name=c.name,
            education=_parse_json(c.education_json),
            work_experience=_parse_json(c.work_experience_json),
            expected_city=c.expected_city,
            position_id=pos.id if pos else 0,
            position_title=pos.title if pos else "",
            interviewer_round1=c.interviewer_round1 or "",
            interviewer_round2=c.interviewer_round2 or "",
            interviewer_round3=c.interviewer_round3 or "",
            team_manager=pos.team.manager.display_name if pos and pos.team and pos.team.manager else "",
            interview_status=c.interview_status,
            interview_status_updated_at=c.interview_status_updated_at.isoformat() if c.interview_status_updated_at else None,
            hr_remark=c.hr_remark,
            reviewed_at=c.reviewed_at.isoformat() if c.reviewed_at else None,
            updated_at=updated_at,
        ))
    # distinct cities for filter
    city_rows = db.query(Candidate.expected_city).filter(
        Candidate.status == "exported",
        Candidate.expected_city.isnot(None),
        Candidate.expected_city != "",
    ).distinct().all()
    cities = sorted([r[0] for r in city_rows])
    return HrCandidateListResponse(total=total, items=result, cities=cities)


@router.get("/positions/{position_id}", response_model=HrPositionDetail)
def hr_position_detail(
    position_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """HR 查看岗位详情（不含关注点）"""
    pos_ids = _get_filtered_hr_positions(db, current_user, None)
    if pos_ids is not None and position_id not in pos_ids:
        raise HTTPException(status_code=403, detail="无权查看此岗位")

    pos = db.query(Position).filter(Position.id == position_id).first()
    if not pos:
        raise HTTPException(status_code=404, detail="岗位不存在")

    return HrPositionDetail(
        id=pos.id,
        title=pos.title,
        description=pos.description,
        creator_name=pos.creator.display_name if pos.creator else "",
        status=pos.status,
    )


# ==================== 批量更新候选人 ====================


class BatchHrUpdateItem(BaseModel):
    candidate_id: int
    status: str | None = None
    interview_status: str | None = None
    interviewer_round1: str | None = None
    interviewer_round2: str | None = None
    interviewer_round3: str | None = None


class BatchHrUpdateRequest(BaseModel):
    updates: list[BatchHrUpdateItem]


class BatchHrUpdateResponse(BaseModel):
    success_count: int
    failed_ids: list[int]


@router.post("/batch-update", response_model=BatchHrUpdateResponse)
def batch_hr_update(
    req: BatchHrUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """批量更新候选人面试状态/面试官"""
    pos_ids = _get_filtered_hr_positions(db, current_user, None)
    cid_list = [u.candidate_id for u in req.updates]
    query = db.query(Candidate).filter(Candidate.id.in_(cid_list))
    query = _apply_position_filter(query, pos_ids)
    rows = query.all()
    cand_map = {c.id: c for c in rows}

    success_count = 0
    failed_ids = []

    for u in req.updates:
        c = cand_map.get(u.candidate_id)
        if not c:
            logger.warning(f"batch_hr_update: candidate {u.candidate_id} not found or no permission")
            failed_ids.append(u.candidate_id)
            continue
        # 更新状态
        if u.status is not None:
            valid_statuses = ("pending", "approved", "rejected", "exported")
            if u.status not in valid_statuses:
                failed_ids.append(u.candidate_id)
                continue
            if c.status != u.status:
                c.status = u.status
        if u.interview_status is not None:
            if len(u.interview_status) > 30:
                failed_ids.append(u.candidate_id)
                continue
            if c.interview_status != u.interview_status:
                db.add(CandidateFollowUp(
                    candidate_id=c.id, user_id=current_user.id,
                    action_type="interview_status",
                    old_value=c.interview_status or "",
                    new_value=u.interview_status,
                ))
                c.interview_status = u.interview_status
                c.interview_status_updated_at = datetime.now(timezone(timedelta(hours=8)))
            else:
                c.interview_status = u.interview_status
        # 更新面试官
        if u.interviewer_round1 is not None:
            c.interviewer_round1 = u.interviewer_round1
        if u.interviewer_round2 is not None:
            c.interviewer_round2 = u.interviewer_round2
        if u.interviewer_round3 is not None:
            c.interviewer_round3 = u.interviewer_round3
        success_count += 1

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量更新失败: {str(e)}")

    # 汇总通知团队经理：面试进度有更新
    if success_count > 0:
        # 批量查询涉及的团队（避免循环内逐个查询）
        team_ids_set = set()
        for u in req.updates:
            c = cand_map.get(u.candidate_id)
            if c and c.position and c.position.team_id:
                team_ids_set.add(c.position.team_id)

        notified_managers = set()
        if team_ids_set:
            teams = db.query(Team).filter(Team.id.in_(team_ids_set)).all()
            for team in teams:
                if team.manager_user_id and team.manager_user_id != current_user.id:
                    notified_managers.add(team.manager_user_id)
        if notified_managers:
            from services.notification_service import send_notification
            for mgr_id in notified_managers:
                send_notification(
                    db, mgr_id,
                    title="面试进度更新",
                    content=f"HR {current_user.display_name} 更新了 {success_count} 位候选人的面试进度",
                    link="/hr",
                )
            db.commit()

    return BatchHrUpdateResponse(success_count=success_count, failed_ids=failed_ids)


# ==================== 导入Excel更新面试状态 ====================

# Excel状态直接保存到系统，不做映射


class ImportPreviewItem(BaseModel):
    matched_candidate_id: int           # 系统候选人ID
    matched_name: str                   # 系统候选人姓名
    current_interview_status: str       # 当前面试进度
    excel_interviewer: str              # 系统候选人的一面面试官
    excel_status: str                   # Excel中找到的状态
    new_interview_status: str           # 将更新的面试进度
    will_update: bool                   # 是否会更新
    reason: str = ""                    # 未匹配原因


class ImportPreviewResponse(BaseModel):
    total_rows: int
    matched_count: int
    unmatched_count: int
    skipped_count: int                  # 跳过的候选人（待跟进面试状态）
    items: list[ImportPreviewItem]


class ImportExcelRow(BaseModel):
    name: str
    position: str = ""
    status: str = ""
    round1_interviewer: str = ""
    round1_time: str = ""
    round1_result: str = ""
    round2_interviewer: str = ""
    round2_time: str = ""
    round2_result: str = ""
    round3_interviewer: str = ""
    round3_time: str = ""
    round3_result: str = ""


@router.post("/import-preview")
def preview_import_excel(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """预览Excel导入内容，返回匹配结果"""
    # 获取HR有权限的岗位ID列表
    pos_ids = _get_filtered_hr_positions(db, current_user, None)
    if pos_ids is not None and not pos_ids:
        return ImportPreviewResponse(total_rows=0, matched_count=0, unmatched_count=0, skipped_count=0, items=[])

    if not file.filename or not file.filename.endswith('.xlsx'):
        raise HTTPException(status_code=400, detail="请上传Excel文件(.xlsx)")

    # 读取Excel
    try:
        content = file.file.read()
        wb = load_workbook(io.BytesIO(content))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取Excel失败: {str(e)}")

    # 解析所有Sheet，建立索引：姓名 -> [Excel行数据]
    # 如果有重名，用一面面试官区分
    excel_data = {}  # name -> list of {interviewer, status, sheet_name, row_num}

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]

        # 动态查找列索引（不同Sheet列位置可能不同）
        col_name = None      # 姓名
        col_status = None   # 状态
        col_interviewer = None  # 一面面试官

        for col in range(1, ws.max_column + 1):
            header = ws.cell(1, col).value
            if header:
                header_str = str(header).strip()
                if header_str == "姓名":
                    col_name = col
                elif header_str == "状态":
                    col_status = col
                elif header_str == "一面面试官":
                    col_interviewer = col

        # 如果找不到关键列，跳过该Sheet
        if not col_name or not col_status or not col_interviewer:
            logger.warning(f"Sheet {sheet_name} 缺少关键列，跳过")
            continue

        for row_num in range(2, ws.max_row + 1):
            name = ws.cell(row_num, col_name).value
            if not name:
                continue
            name = str(name).strip()
            status = str(ws.cell(row_num, col_status).value or "").strip()
            round1_interviewer = str(ws.cell(row_num, col_interviewer).value or "").strip()

            if name not in excel_data:
                excel_data[name] = []
            excel_data[name].append({
                'interviewer': round1_interviewer,
                'status': status,
                'sheet_name': sheet_name,
                'row_num': row_num
            })

    # 获取所有已发送HR的候选人，遍历匹配Excel中的状态（只获取有权限的岗位）
    query = db.query(Candidate).options(
        joinedload(Candidate.position)
    ).filter(Candidate.status == 'exported')
    query = _apply_position_filter(query, pos_ids)
    candidates = query.all()

    items = []
    matched_count = 0
    unmatched_count = 0
    skipped_count = 0

    for c in candidates:
        name = c.name.strip() if c.name else ""
        if not name:
            continue

        # 当前状态
        current_status = c.interview_status or ""

        # 在Excel中查找该候选人
        excel_rows = excel_data.get(name, [])
        matched_excel = None
        reason = ""

        if len(excel_rows) == 0:
            # Excel中没有该候选人
            reason = "Excel中未找到该候选人"
        elif all(not r['status'] for r in excel_rows):
            # Excel中有该候选人但状态全为空
            reason = "Excel中状态为空，已跳过"
        elif len(excel_rows) == 1:
            # Excel中姓名唯一，直接匹配
            matched_excel = excel_rows[0] if excel_rows[0]['status'] else None
            if not matched_excel:
                reason = "Excel中状态为空，已跳过"
        else:
            # Excel中有重名，用一面面试官区分
            # 先过滤掉状态为空的行
            valid_rows = [row for row in excel_rows if row['status']]
            if not valid_rows:
                reason = "Excel中状态为空，已跳过"
            else:
                c_interviewer = c.interviewer_round1.strip() if c.interviewer_round1 else ""
                matched_list = [row for row in valid_rows if row['interviewer'] == c_interviewer]
                if len(matched_list) == 1:
                    matched_excel = matched_list[0]
                elif len(matched_list) > 1:
                    reason = "Excel中存在多条同名同面试官记录"
                else:
                    reason = "Excel中存在同名候选人，但面试官不匹配"

        # 确定新的面试进度
        if matched_excel:
            # 直接使用Excel的状态，不做映射
            new_status = matched_excel['status']
            will_update = current_status != new_status
            items.append(ImportPreviewItem(
                matched_candidate_id=c.id,
                matched_name=c.name,
                current_interview_status=current_status,
                excel_interviewer=matched_excel['interviewer'],
                excel_status=matched_excel['status'],
                new_interview_status=new_status,
                will_update=will_update,
                reason=""
            ))
            matched_count += 1
        else:
            # 未在Excel中匹配到
            items.append(ImportPreviewItem(
                matched_candidate_id=c.id,
                matched_name=c.name,
                current_interview_status=current_status,
                excel_interviewer=c.interviewer_round1 or "",
                excel_status="",
                new_interview_status="",
                will_update=False,
                reason=reason
            ))
            unmatched_count += 1

    return ImportPreviewResponse(
        total_rows=len(items),
        matched_count=matched_count,
        unmatched_count=unmatched_count,
        skipped_count=skipped_count,
        items=items
    )


class ImportConfirmRequest(BaseModel):
    updates: list[dict]  # [{"candidate_id": 1, "interview_status": "已跟进面试"}, ...]


class ImportConfirmResponse(BaseModel):
    success_count: int
    failed_count: int
    messages: list[str]


@router.post("/import-confirm", response_model=ImportConfirmResponse)
def confirm_import_excel(
    req: ImportConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """确认导入，批量更新候选人面试状态（单事务原子提交）"""
    pos_ids = _get_filtered_hr_positions(db, current_user, None)
    success_count = 0
    failed_count = 0
    messages = []

    # 一次性查出所有需要更新的候选人
    cid_list = [u.get("candidate_id") for u in req.updates if u.get("candidate_id")]
    candidates_map = {}
    if cid_list:
        query = db.query(Candidate).filter(Candidate.id.in_(cid_list))
        query = _apply_position_filter(query, pos_ids)
        rows = query.all()
        candidates_map = {c.id: c for c in rows}

    for update in req.updates:
        candidate_id = update.get("candidate_id")
        new_status = update.get("interview_status")

        if not candidate_id or not new_status:
            failed_count += 1
            messages.append(f"候选人ID {candidate_id} 缺少面试状态，已跳过")
            continue

        # 截断超长状态
        if len(new_status) > 30:
            new_status = new_status[:30]

        candidate = candidates_map.get(candidate_id)
        if not candidate:
            failed_count += 1
            messages.append(f"候选人ID {candidate_id} 不存在或无权限")
            continue

        old_status = candidate.interview_status
        if old_status != new_status:
            db.add(CandidateFollowUp(
                candidate_id=candidate_id, user_id=current_user.id,
                action_type="interview_status",
                old_value=old_status or "",
                new_value=new_status,
            ))
            candidate.interview_status_updated_at = datetime.now(timezone(timedelta(hours=8)))
        candidate.interview_status = new_status
        success_count += 1
        messages.append(f"{candidate.name}: {old_status or '无'} -> {new_status}")

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量更新失败: {str(e)}")

    return ImportConfirmResponse(
        success_count=success_count,
        failed_count=failed_count,
        messages=messages
    )


# ─── Leader 面试看板（只读） ───────────────────────────────────────────

leader_board_router = APIRouter(prefix="/api/leader/interview-board", tags=["Leader面试看板"])


def _require_leader(current_user: User = Depends(get_current_user)) -> User:
    """仅 leader 角色可访问"""
    if current_user.role != "leader":
        raise HTTPException(status_code=403, detail="仅 Leader 可访问面试看板")
    return current_user


def _get_direction_candidate_ids(db: Session, leader_user: User) -> list[int]:
    """获取 leader 所属方向的成员发送给 HR 的候选人 ID 列表"""
    # 1. 获取 leader 负责的方向
    dir_ids = [
        m.org_id for m in db.query(OrgMembership).filter(
            OrgMembership.user_id == leader_user.id,
            OrgMembership.org_type == "direction",
            OrgMembership.role == "lead",
        ).all()
    ]
    if not dir_ids:
        return []
    # 2. 获取这些方向中的所有成员（含 leader 自己）
    member_ids = [
        m.user_id for m in db.query(OrgMembership).filter(
            OrgMembership.org_type == "direction",
            OrgMembership.org_id.in_(dir_ids),
        ).all()
    ]
    if not member_ids:
        return []
    # 3. 查找这些成员发送给 HR 的候选人
    candidate_ids = [
        f.candidate_id for f in db.query(CandidateFollowUp.candidate_id).filter(
            CandidateFollowUp.action_type == "status",
            CandidateFollowUp.new_value == "已发送HR",
            CandidateFollowUp.user_id.in_(member_ids),
        ).distinct().all()
    ]
    return candidate_ids


@leader_board_router.get("/stats", response_model=HrStats)
def leader_board_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_leader),
):
    """Leader 面试看板统计"""
    cid_list = _get_direction_candidate_ids(db, current_user)
    if not cid_list:
        return HrStats()

    today_start = datetime.now(_TZ_CN).replace(hour=0, minute=0, second=0, microsecond=0)

    status_rows = (
        db.query(Candidate.interview_status, func.count(Candidate.id))
        .filter(Candidate.status == "exported", Candidate.id.in_(cid_list))
        .group_by(Candidate.interview_status)
        .all()
    )
    today_rows = (
        db.query(Candidate.interview_status, func.count(Candidate.id))
        .filter(
            Candidate.status == "exported",
            Candidate.id.in_(cid_list),
            or_(
                Candidate.interview_status_updated_at >= today_start,
                Candidate.reviewed_at >= today_start,
            ),
        )
        .group_by(Candidate.interview_status)
        .all()
    )

    _BUILTIN = {"待跟进面试", "已跟进面试", "被其他部门锁定"}
    stats = HrStats()
    for s, cnt in status_rows:
        s = s or "待跟进面试"
        if s == "待跟进面试":
            stats.total_pending += cnt
        elif s == "已跟进面试":
            stats.total_scheduled += cnt
        elif s == "被其他部门锁定":
            stats.total_locked += cnt
        else:
            stats.other_statuses[s] = stats.other_statuses.get(s, 0) + cnt
    for s, cnt in today_rows:
        s = s or "待跟进面试"
        if s == "待跟进面试":
            stats.today_pending += cnt
        elif s == "已跟进面试":
            stats.today_scheduled += cnt
        elif s == "被其他部门锁定":
            stats.today_locked += cnt
        else:
            stats.today_other_statuses[s] = stats.today_other_statuses.get(s, 0) + cnt
    return stats


@leader_board_router.get("/candidates", response_model=HrCandidateListResponse)
def leader_board_candidates(
    interview_status: str | None = Query(None),
    search: str | None = Query(None),
    position_id: int | None = Query(None),
    city: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_leader),
):
    """Leader 面试看板候选人列表"""
    cid_list = _get_direction_candidate_ids(db, current_user)
    if not cid_list:
        return HrCandidateListResponse(total=0, items=[])

    latest_follow_sub = (
        select(
            CandidateFollowUp.candidate_id,
            func.max(CandidateFollowUp.created_at).label("latest_follow_at")
        )
        .group_by(CandidateFollowUp.candidate_id)
        .subquery()
    )

    query = (
        db.query(Candidate, latest_follow_sub.c.latest_follow_at)
        .outerjoin(latest_follow_sub, Candidate.id == latest_follow_sub.c.candidate_id)
        .options(
            joinedload(Candidate.position).joinedload(Position.creator),
            joinedload(Candidate.position).joinedload(Position.team).joinedload(Team.manager),
        )
        .filter(Candidate.status == "exported", Candidate.id.in_(cid_list))
    )

    if interview_status:
        if interview_status == "待跟进面试":
            query = query.filter(
                (Candidate.interview_status == interview_status) |
                (Candidate.interview_status.is_(None))
            )
        else:
            query = query.filter(Candidate.interview_status == interview_status)
    if search:
        query = query.filter(Candidate.name.contains(search.strip()))
    if position_id:
        query = query.filter(Candidate.position_id == position_id)
    if city:
        query = query.filter(Candidate.expected_city == city)

    total = query.count()
    rows = query.order_by(Candidate.reviewed_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for c, latest_follow_at in rows:
        pos = c.position
        result.append(HrCandidateItem(
            candidate_id=c.id,
            name=c.name,
            education=_parse_json(c.education_json),
            work_experience=_parse_json(c.work_experience_json),
            expected_city=c.expected_city,
            position_id=pos.id if pos else 0,
            position_title=pos.title if pos else "",
            interviewer_round1=c.interviewer_round1 or "",
            interviewer_round2=c.interviewer_round2 or "",
            interviewer_round3=c.interviewer_round3 or "",
            team_manager=pos.team.manager.display_name if pos and pos.team and pos.team.manager else "",
            interview_status=c.interview_status,
            interview_status_updated_at=c.interview_status_updated_at.isoformat() if c.interview_status_updated_at else None,
            hr_remark=c.hr_remark,
            reviewed_at=c.reviewed_at.isoformat() if c.reviewed_at else None,
            updated_at=latest_follow_at.isoformat() if latest_follow_at else None,
        ))

    city_rows = db.query(Candidate.expected_city).filter(
        Candidate.status == "exported", Candidate.id.in_(cid_list),
        Candidate.expected_city.isnot(None), Candidate.expected_city != "",
    ).distinct().all()
    cities = sorted([r[0] for r in city_rows])
    return HrCandidateListResponse(total=total, items=result, cities=cities)


@leader_board_router.get("/positions")
def leader_board_positions(
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_leader),
):
    """Leader 面试看板关联的岗位列表"""
    cid_list = _get_direction_candidate_ids(db, current_user)
    if not cid_list:
        return []
    pos_ids = [
        r[0] for r in db.query(Candidate.position_id).filter(
            Candidate.id.in_(cid_list), Candidate.status == "exported",
        ).distinct().all()
    ]
    if not pos_ids:
        return []
    positions = db.query(Position).filter(Position.id.in_(pos_ids)).all()
    return [{"id": p.id, "title": p.title} for p in positions]
