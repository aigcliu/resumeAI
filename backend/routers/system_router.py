"""系统管理 API：邮件拉取状态、手动触发、系统统计"""

from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, cast, Date
from database import get_db
from models import User, Position, Candidate, EmailFetchLog
from dependencies import require_admin, get_current_user

router = APIRouter(prefix="/api/system", tags=["系统管理"])


@router.get("/email-status")
def get_email_status(_admin: User = Depends(require_admin)):
    from services.scheduler import get_scheduler_status
    return get_scheduler_status()


@router.post("/fetch-now")
def fetch_now(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    from services.email_fetcher import fetch_emails_now
    result = fetch_emails_now(db)
    return result


@router.get("/stats")
def get_stats(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
    log_page: int = Query(1, ge=1),
    log_page_size: int = Query(25, ge=1, le=100),
):
    total_positions = db.query(func.count(Position.id)).scalar()
    active_positions = db.query(func.count(Position.id)).filter(Position.status == "active").scalar()
    total_candidates = db.query(func.count(Candidate.id)).scalar()

    pending_count = (
        db.query(func.count(Candidate.id))
        .filter(Candidate.status == "pending")
        .scalar()
    )
    approved_count = (
        db.query(func.count(Candidate.id))
        .filter(Candidate.status == "approved")
        .scalar()
    )
    rejected_count = (
        db.query(func.count(Candidate.id))
        .filter(Candidate.status == "rejected")
        .scalar()
    )

    _TZ_CN = timezone(timedelta(hours=8))
    today_start = datetime.now(_TZ_CN).replace(hour=0, minute=0, second=0, microsecond=0)
    today_new = (
        db.query(func.count(Candidate.id))
        .filter(Candidate.created_at >= today_start)
        .scalar()
    )

    # 拉取日志分页
    log_total = db.query(func.count(EmailFetchLog.id)).scalar()
    recent_logs = (
        db.query(EmailFetchLog)
        .order_by(EmailFetchLog.fetch_time.desc())
        .offset((log_page - 1) * log_page_size)
        .limit(log_page_size)
        .all()
    )

    return {
        "total_positions": total_positions,
        "active_positions": active_positions,
        "total_candidates": total_candidates,
        "pending_candidates": pending_count,
        "approved_candidates": approved_count,
        "rejected_candidates": rejected_count,
        "today_new_candidates": today_new,
        "fetch_log_total": log_total,
        "recent_fetch_logs": [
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
        ],
    }


@router.get("/analytics")
def get_analytics(
    days: int = Query(30, ge=7, le=365),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """数据分析：趋势、分布、岗位排行"""
    _TZ_CN = timezone(timedelta(hours=8))
    start_date = datetime.now(_TZ_CN) - timedelta(days=days)

    # 每日新增候选人趋势
    daily_rows = (
        db.query(
            func.date(Candidate.created_at).label("date"),
            func.count(Candidate.id).label("count"),
        )
        .filter(Candidate.created_at >= start_date)
        .group_by(func.date(Candidate.created_at))
        .order_by(func.date(Candidate.created_at))
        .all()
    )
    daily_trend = [{"date": str(r.date), "count": r.count} for r in daily_rows]

    # 候选人状态分布
    status_rows = (
        db.query(Candidate.status, func.count(Candidate.id))
        .group_by(Candidate.status)
        .all()
    )
    status_dist = {s: c for s, c in status_rows}

    # 学校档次分布
    school_rows = (
        db.query(Candidate.school_level, func.count(Candidate.id))
        .filter(Candidate.school_level.isnot(None))
        .group_by(Candidate.school_level)
        .all()
    )
    school_dist = {s: c for s, c in school_rows}

    # 优先级分布
    priority_rows = (
        db.query(Candidate.candidate_priority, func.count(Candidate.id))
        .filter(Candidate.candidate_priority.isnot(None))
        .group_by(Candidate.candidate_priority)
        .all()
    )
    priority_dist = {p: c for p, c in priority_rows}

    # 各岗位候选人数排行（TOP 10）
    position_rows = (
        db.query(Position.title, func.count(Candidate.id).label("cnt"))
        .join(Candidate, Candidate.position_id == Position.id)
        .group_by(Position.id, Position.title)
        .order_by(func.count(Candidate.id).desc())
        .limit(10)
        .all()
    )
    position_ranking = [{"title": r.title, "count": r.cnt} for r in position_rows]

    # 平均分统计
    avg_ability = db.query(func.avg(Candidate.ability_score)).filter(
        Candidate.ability_score.isnot(None)).scalar()
    avg_match = db.query(func.avg(Candidate.job_match_score)).filter(
        Candidate.job_match_score.isnot(None)).scalar()

    # ── AI打分准确率分析（对比 AI suggestion vs 人工审核结果） ──
    # 只统计已有人工决策（approved/rejected）且已打分的候选人
    reviewed = (
        db.query(Candidate)
        .filter(
            Candidate.status.in_(["approved", "rejected", "exported"]),
            Candidate.suggestion.isnot(None),
            Candidate.ability_score.isnot(None),
        )
        .all()
    )

    # AI推荐 = suggestion 包含"推荐"且不包含"不推荐"
    def ai_positive(c):
        s = c.suggestion or ""
        return "推荐" in s and "不推荐" not in s

    total_reviewed = len(reviewed)
    ai_pos = [c for c in reviewed if ai_positive(c)]       # AI认为推荐
    ai_neg = [c for c in reviewed if not ai_positive(c)]    # AI认为不推荐
    human_pos = [c for c in reviewed if c.status in ("approved", "exported")]  # 人工通过
    human_neg = [c for c in reviewed if c.status == "rejected"]                # 人工淘汰

    # AI推荐且人工也通过
    true_pos = len([c for c in ai_pos if c.status in ("approved", "exported")])
    # AI推荐但人工淘汰（误判为优）
    false_pos = len([c for c in ai_pos if c.status == "rejected"])
    # AI不推荐但人工通过（遗漏）
    false_neg = len([c for c in ai_neg if c.status in ("approved", "exported")])
    # AI不推荐且人工也淘汰
    true_neg = len([c for c in ai_neg if c.status == "rejected"])

    precision = round(true_pos / len(ai_pos) * 100, 1) if ai_pos else None
    recall = round(true_pos / len(human_pos) * 100, 1) if human_pos else None
    accuracy = round((true_pos + true_neg) / total_reviewed * 100, 1) if total_reviewed else None

    # 按分数段统计人工通过率
    score_bands = []
    for lo, hi, label in [(0, 39, "0-39"), (40, 59, "40-59"), (60, 74, "60-74"), (75, 89, "75-89"), (90, 100, "90-100")]:
        band = [c for c in reviewed if c.ability_score is not None and lo <= c.ability_score <= hi]
        band_pass = len([c for c in band if c.status in ("approved", "exported")])
        score_bands.append({
            "range": label,
            "total": len(band),
            "passed": band_pass,
            "pass_rate": round(band_pass / len(band) * 100, 1) if band else None,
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
    feedback_rows = (
        db.query(Candidate.score_feedback, func.count(Candidate.id))
        .filter(Candidate.score_feedback.isnot(None))
        .group_by(Candidate.score_feedback)
        .all()
    )
    feedback_dist = {f: c for f, c in feedback_rows}

    # 按 score_version 分组统计反馈
    version_feedback_rows = (
        db.query(
            Candidate.score_version,
            Candidate.score_feedback,
            func.count(Candidate.id),
        )
        .filter(Candidate.score_feedback.isnot(None))
        .group_by(Candidate.score_version, Candidate.score_feedback)
        .all()
    )
    version_feedback = {}
    for ver, fb, cnt in version_feedback_rows:
        ver = ver or "unknown"
        version_feedback.setdefault(ver, {})
        version_feedback[ver][fb] = cnt

    return {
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
    }
