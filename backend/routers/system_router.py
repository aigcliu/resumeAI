"""系统管理 API：邮件拉取状态、手动触发、系统统计"""

from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, cast, Date, select, case, and_, literal
from database import get_db
from config import settings
from models import User, Position, Candidate, EmailFetchLog, Team, CandidateFollowUp
from dependencies import require_admin, get_current_user
from utils.cache import (
    get_analytics as cache_get_analytics, set_analytics as cache_set_analytics,
    get_stats as cache_get_stats, set_stats as cache_set_stats,
)

router = APIRouter(prefix="/api/system", tags=["系统管理"])


@router.get("/email-status")
def get_email_status(_admin: User = Depends(require_admin)):
    from services.scheduler import get_scheduler_status
    return get_scheduler_status()


@router.get("/resume-inbox")
def get_resume_inbox(_user: User = Depends(get_current_user)):
    return {"email": settings.RESUME_INBOX}


@router.post("/fetch-now")
def fetch_now(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    from services.email_fetcher import fetch_emails_now
    result = fetch_emails_now(db)
    return result


@router.get("/stats")
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    team_id: int | None = Query(None),
    days: int | None = Query(None, ge=7, le=365),
    log_page: int = Query(1, ge=1),
    log_page_size: int = Query(25, ge=1, le=100),
):
    """系统统计（admin 全局或按团队，manager 自动限定本团队）"""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可查看统计")

    # manager 自动限定本团队
    filter_team_ids = None
    if current_user.role == "manager":
        managed = db.query(Team).filter(Team.manager_user_id == current_user.id).all()
        filter_team_ids = [t.id for t in managed]
    elif team_id:
        filter_team_ids = [team_id]

    # 缓存查找
    cache_key = (
        tuple(sorted(filter_team_ids)) if filter_team_ids else None,
        current_user.role, current_user.id, days, log_page, log_page_size,
    )
    cached = cache_get_stats(cache_key)
    if cached is not None:
        return cached

    # 日期过滤
    _TZ_CN = timezone(timedelta(hours=8))
    start_date = None
    if days:
        start_date = datetime.now(_TZ_CN) - timedelta(days=days)

    # 构建岗位基础过滤
    pos_query = db.query(Position)
    cand_query = db.query(Candidate)
    if filter_team_ids:
        pos_query = pos_query.filter(Position.team_id.in_(filter_team_ids))
        pid_sub = db.query(Position.id).filter(Position.team_id.in_(filter_team_ids)).subquery()
        cand_query = cand_query.filter(Candidate.position_id.in_(select(pid_sub)))
    if start_date:
        cand_query = cand_query.filter(Candidate.created_at >= start_date)

    total_positions = pos_query.count()
    active_positions = pos_query.filter(Position.status == "active").count()
    total_candidates = cand_query.count()

    pending_count = cand_query.filter(Candidate.status.in_(["pending", "approved"])).count()
    exported_count = cand_query.filter(Candidate.status == "exported").count()
    rejected_count = cand_query.filter(Candidate.status == "rejected").count()

    today_start = datetime.now(_TZ_CN).replace(hour=0, minute=0, second=0, microsecond=0)
    today_new = cand_query.filter(Candidate.created_at >= today_start).count()

    result = {
        "total_positions": total_positions,
        "active_positions": active_positions,
        "total_candidates": total_candidates,
        "pending_candidates": pending_count,
        "exported_candidates": exported_count,
        "rejected_candidates": rejected_count,
        "today_new_candidates": today_new,
    }

    # 拉取日志仅对 admin 展示
    if current_user.role == "admin" and not team_id:
        log_total = db.query(func.count(EmailFetchLog.id)).scalar()
        recent_logs = (
            db.query(EmailFetchLog)
            .order_by(EmailFetchLog.fetch_time.desc())
            .offset((log_page - 1) * log_page_size)
            .limit(log_page_size)
            .all()
        )
        result["fetch_log_total"] = log_total
        result["recent_fetch_logs"] = [
            {
                "id": log.id,
                "email_uid": log.email_uid,
                "subject": log.subject,
                "fetch_time": log.fetch_time.isoformat(),
                "status": log.status,
                "attachment_count": log.attachment_count,
                "error_message": log.error_message,
            }
            for log in recent_logs
        ]
    else:
        result["fetch_log_total"] = 0
        result["recent_fetch_logs"] = []

    cache_set_stats(cache_key, result)
    return result


@router.get("/analytics")
def get_analytics(
    days: int | None = Query(None, ge=7, le=365),
    team_id: int | None = Query(None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """数据分析：趋势、分布、岗位排行（支持按团队过滤）"""
    if _user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可查看数据分析")

    # manager 自动限定本团队
    filter_team_ids = None
    if _user.role == "manager":
        managed = db.query(Team).filter(Team.manager_user_id == _user.id).all()
        filter_team_ids = [t.id for t in managed]
    elif team_id:
        filter_team_ids = [team_id]

    _TZ_CN = timezone(timedelta(hours=8))
    start_date = datetime.now(_TZ_CN) - timedelta(days=days) if days else None

    # 缓存查找
    cache_key = (tuple(sorted(filter_team_ids)) if filter_team_ids else None, days)
    cached = cache_get_analytics(cache_key)
    if cached is not None:
        return cached

    # 构建带团队过滤的候选人查询条件（物化 position_ids 避免重复子查询）
    _filter_pid_list = None
    if filter_team_ids:
        _filter_pid_list = [p[0] for p in db.query(Position.id).filter(
            Position.team_id.in_(filter_team_ids)
        ).all()]

    def _cand_filter(q, date_filter=True):
        if _filter_pid_list is not None:
            q = q.filter(Candidate.position_id.in_(_filter_pid_list))
        if date_filter and start_date is not None:
            q = q.filter(Candidate.created_at >= start_date)
        return q

    # 每日新增候选人趋势
    daily_q = db.query(
        func.date(Candidate.created_at).label("date"),
        func.count(Candidate.id).label("count"),
    )
    if start_date is not None:
        daily_q = daily_q.filter(Candidate.created_at >= start_date)
    daily_q = _cand_filter(daily_q, date_filter=False)
    daily_rows = (
        daily_q
        .group_by(func.date(Candidate.created_at))
        .order_by(func.date(Candidate.created_at))
        .all()
    )
    daily_trend = [{"date": str(r.date), "count": r.count} for r in daily_rows]

    # 候选人状态分布
    status_q = db.query(Candidate.status, func.count(Candidate.id))
    status_q = _cand_filter(status_q)
    status_rows = status_q.group_by(Candidate.status).all()
    status_dist = {s: c for s, c in status_rows}

    # 学校档次分布（合并同义值）
    _SCHOOL_MERGE = {
        '顶级名校': '顶级名校', '顶级': '顶级名校',
        '985档': '985', '985': '985',
        '211档': '211', '211': '211',
        '普通本科': '普通本科', '普通': '普通本科',
        '专科': '专科',
        '无学历': '专科', '无学历/专科': '专科',
        '海外名校': '海外名校', '海外': '海外',
    }
    school_q = db.query(Candidate.school_level, func.count(Candidate.id)).filter(Candidate.school_level.isnot(None))
    school_q = _cand_filter(school_q)
    school_rows = school_q.group_by(Candidate.school_level).all()
    school_dist: dict[str, int] = {}
    for s, c in school_rows:
        merged = _SCHOOL_MERGE.get(s, s)
        school_dist[merged] = school_dist.get(merged, 0) + c

    # 优先级分布
    priority_q = db.query(Candidate.candidate_priority, func.count(Candidate.id)).filter(Candidate.candidate_priority.isnot(None))
    priority_q = _cand_filter(priority_q)
    priority_rows = priority_q.group_by(Candidate.candidate_priority).all()
    priority_dist = {p: c for p, c in priority_rows}

    # 各岗位候选人数排行（TOP 10）
    pos_rank_q = db.query(Position.title, func.count(Candidate.id).label("cnt")).join(Candidate, Candidate.position_id == Position.id)
    if start_date is not None:
        pos_rank_q = pos_rank_q.filter(Candidate.created_at >= start_date)
    if filter_team_ids:
        pos_rank_q = pos_rank_q.filter(Position.team_id.in_(filter_team_ids))
    position_rows = (
        pos_rank_q
        .group_by(Position.id, Position.title)
        .order_by(func.count(Candidate.id).desc())
        .limit(10)
        .all()
    )
    position_ranking = [{"title": r.title, "count": r.cnt} for r in position_rows]

    # 平均分统计
    avg_ability_q = db.query(func.avg(Candidate.ability_score)).filter(Candidate.ability_score.isnot(None))
    avg_ability_q = _cand_filter(avg_ability_q)
    avg_ability = avg_ability_q.scalar()
    avg_match_q = db.query(func.avg(Candidate.job_match_score)).filter(Candidate.job_match_score.isnot(None))
    avg_match_q = _cand_filter(avg_match_q)
    avg_match = avg_match_q.scalar()

    # ── AI打分准确率分析（对比 AI suggestion vs 人工最终结果） ──
    # 只取已有最终结果的候选人：exported（真正通过）和 rejected（真正淘汰）

    # AI推荐 = suggestion 包含"推荐"且不包含"不推荐"
    ai_positive_cond = and_(
        Candidate.suggestion.contains("推荐"),
        ~Candidate.suggestion.contains("不推荐"),
    )
    reviewed_base = db.query(Candidate).filter(
        Candidate.status.in_(["rejected", "exported"]),
        Candidate.suggestion.isnot(None),
        Candidate.ability_score.isnot(None),
    )
    reviewed_base = _cand_filter(reviewed_base)

    # 使用 SQL 聚合计算混淆矩阵
    confusion = reviewed_base.with_entities(
        func.count(Candidate.id).label("total"),
        func.sum(case((and_(ai_positive_cond, Candidate.status == "exported"), 1), else_=0)).label("true_pos"),
        func.sum(case((and_(ai_positive_cond, Candidate.status == "rejected"), 1), else_=0)).label("false_pos"),
        func.sum(case((and_(~ai_positive_cond, Candidate.status == "exported"), 1), else_=0)).label("false_neg"),
        func.sum(case((and_(~ai_positive_cond, Candidate.status == "rejected"), 1), else_=0)).label("true_neg"),
    ).first()

    total_reviewed = confusion.total or 0
    true_pos = confusion.true_pos or 0
    false_pos = confusion.false_pos or 0
    false_neg = confusion.false_neg or 0
    true_neg = confusion.true_neg or 0

    ai_pos_total = true_pos + false_pos
    human_pos_total = true_pos + false_neg

    precision = round(true_pos / ai_pos_total * 100, 1) if ai_pos_total else None
    recall = round(true_pos / human_pos_total * 100, 1) if human_pos_total else None
    accuracy = round((true_pos + true_neg) / total_reviewed * 100, 1) if total_reviewed else None

    # 按分数段统计人工通过率（SQL 聚合）
    score_bands = []
    for lo, hi, label in [(0, 39, "0-39"), (40, 59, "40-59"), (60, 74, "60-74"), (75, 89, "75-89"), (90, 100, "90-100")]:
        band_q = reviewed_base.filter(
            Candidate.ability_score >= lo,
            Candidate.ability_score <= hi,
        )
        band_row = band_q.with_entities(
            func.count(Candidate.id),
            func.sum(case((Candidate.status == "exported", 1), else_=0)),
        ).first()
        band_total = band_row[0] or 0
        band_pass = band_row[1] or 0
        score_bands.append({
            "range": label,
            "total": band_total,
            "passed": band_pass,
            "pass_rate": round(band_pass / band_total * 100, 1) if band_total else None,
        })

    scoring_accuracy = {
        "total_reviewed": total_reviewed,
        "precision": precision,
        "recall": recall,
        "accuracy": accuracy,
        "true_positive": true_pos,
        "false_positive": false_pos,
        "false_negative": false_neg,
        "true_negative": true_neg,
        "score_band_pass_rates": score_bands,
    }

    # ── 人工评分反馈统计 ──
    feedback_q = db.query(Candidate.score_feedback, func.count(Candidate.id)).filter(Candidate.score_feedback.isnot(None))
    feedback_q = _cand_filter(feedback_q)
    feedback_rows = feedback_q.group_by(Candidate.score_feedback).all()
    feedback_dist = {f: c for f, c in feedback_rows}

    # 按 score_version 分组统计反馈
    vf_q = db.query(
        Candidate.score_version,
        Candidate.score_feedback,
        func.count(Candidate.id),
    ).filter(Candidate.score_feedback.isnot(None))
    vf_q = _cand_filter(vf_q)
    version_feedback_rows = vf_q.group_by(Candidate.score_version, Candidate.score_feedback).all()
    version_feedback = {}
    for ver, fb, cnt in version_feedback_rows:
        ver = ver or "unknown"
        version_feedback.setdefault(ver, {})
        version_feedback[ver][fb] = cnt

    # ── 招聘漏斗统计 ──
    # 业务含义：待筛选/通过 都是中间态，exported(已发送HR) 才是真正筛选通过
    funnel_total = _cand_filter(db.query(func.count(Candidate.id))).scalar() or 0
    funnel_exported = _cand_filter(
        db.query(func.count(Candidate.id)).filter(Candidate.status == "exported")
    ).scalar() or 0
    funnel_interview_followed = _cand_filter(
        db.query(func.count(Candidate.id)).filter(
            Candidate.status == "exported", Candidate.interview_status == "已跟进面试",
        )
    ).scalar() or 0
    funnel_interview_locked = _cand_filter(
        db.query(func.count(Candidate.id)).filter(
            Candidate.status == "exported", Candidate.interview_status == "被其他部门锁定",
        )
    ).scalar() or 0

    # ── 漏斗各阶段平均耗时 ──
    def _avg_hours(deltas):
        valid = [d for d in deltas if d is not None and d.total_seconds() > 0]
        if not valid:
            return None
        return round(sum(d.total_seconds() for d in valid) / len(valid) / 3600, 1)

    # 1) 投递→AI打分: avg(scored_at - created_at)
    scored_rows = _cand_filter(
        db.query(Candidate.created_at, Candidate.scored_at).filter(Candidate.scored_at.isnot(None))
    ).all()
    submit_to_score = [r.scored_at - r.created_at for r in scored_rows]

    # 构建 FollowUp 团队+日期过滤子查询
    def _fup_team_filter(q):
        q = q.join(Candidate, CandidateFollowUp.candidate_id == Candidate.id)
        if start_date is not None:
            q = q.filter(Candidate.created_at >= start_date)
        if _filter_pid_list is not None:
            q = q.filter(Candidate.position_id.in_(_filter_pid_list))
        return q

    # 2) 投递→筛选通过(已发送HR): FollowUp(new_value="已发送HR").created_at - Candidate.created_at
    exported_fups = _fup_team_filter(
        db.query(CandidateFollowUp.candidate_id, CandidateFollowUp.created_at).filter(
            CandidateFollowUp.action_type == "status", CandidateFollowUp.new_value == "已发送HR",
        )
    ).all()
    submit_to_exported = []
    if exported_fups:
        exp_cids = list(set(f.candidate_id for f in exported_fups))
        cand_created = dict(db.query(Candidate.id, Candidate.created_at).filter(Candidate.id.in_(exp_cids)).all())
        submit_to_exported = [f.created_at - cand_created[f.candidate_id] for f in exported_fups if f.candidate_id in cand_created]

    # 3) 已发送HR→已跟进面试
    interview_rows = _cand_filter(
        db.query(Candidate.id, Candidate.interview_status_updated_at).filter(
            Candidate.interview_status == "已跟进面试", Candidate.interview_status_updated_at.isnot(None),
        )
    ).all()
    exported_to_interview = []
    if interview_rows:
        int_cids = [c.id for c in interview_rows]
        exported_map = dict(
            db.query(CandidateFollowUp.candidate_id, func.max(CandidateFollowUp.created_at)).filter(
                CandidateFollowUp.candidate_id.in_(int_cids),
                CandidateFollowUp.action_type == "status", CandidateFollowUp.new_value == "已发送HR",
            ).group_by(CandidateFollowUp.candidate_id).all()
        )
        exported_to_interview = [c.interview_status_updated_at - exported_map[c.id] for c in interview_rows if c.id in exported_map]

    funnel_duration = {
        "submit_to_score_hours": _avg_hours(submit_to_score),
        "submit_to_exported_hours": _avg_hours(submit_to_exported),
        "exported_to_interview_hours": _avg_hours(exported_to_interview),
    }

    result = {
        "daily_trend": daily_trend,
        "status_distribution": status_dist,
        "school_distribution": school_dist,
        "priority_distribution": priority_dist,
        "position_ranking": position_ranking,
        "avg_ability_score": round(avg_ability, 1) if avg_ability else 0,
        "avg_job_match_score": round(avg_match, 1) if avg_match else 0,
        "scoring_accuracy": scoring_accuracy,
        "feedback_distribution": feedback_dist,
        "version_feedback": version_feedback,
        "funnel": {
            "total": funnel_total,
            "exported": funnel_exported,
            "interview_followed": funnel_interview_followed,
            "interview_locked": funnel_interview_locked,
        },
        "funnel_duration": funnel_duration,
    }

    cache_set_analytics(cache_key, result)
    return result
