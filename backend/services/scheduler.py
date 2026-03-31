"""APScheduler 配置 — 定时邮件拉取任务"""

import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from config import settings

logger = logging.getLogger("scheduler")

_scheduler: BackgroundScheduler | None = None
_last_fetch_time: str | None = None


def _email_fetch_job():
    """定时任务：拉取邮件 + 重试失败的打分"""
    global _last_fetch_time
    from datetime import datetime, timezone, timedelta
    from services.email_fetcher import fetch_emails, retry_failed_scoring

    logger.info("定时邮件拉取任务开始执行")
    result = fetch_emails()
    _last_fetch_time = datetime.now(timezone(timedelta(hours=8))).isoformat()
    logger.info(f"定时邮件拉取任务完成: {result.get('message', '')}")

    # 重试之前打分失败的候选人
    retry_result = retry_failed_scoring()
    if retry_result.get("retry_count", 0) > 0:
        logger.info(f"重试打分结果: {retry_result.get('message', '')}")


def start_scheduler():
    """启动定时任务调度器"""
    global _scheduler
    if _scheduler is not None:
        return

    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        _email_fetch_job,
        trigger=IntervalTrigger(minutes=settings.EMAIL_FETCH_INTERVAL),
        id="email_fetch",
        name="定时邮件拉取",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(f"调度器已启动，邮件拉取间隔: {settings.EMAIL_FETCH_INTERVAL} 分钟")


def stop_scheduler():
    """停止调度器"""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("调度器已停止")


def _get_last_fetch_time() -> str | None:
    """从数据库获取最近一次拉取时间，内存变量优先"""
    global _last_fetch_time
    if _last_fetch_time:
        return _last_fetch_time
    try:
        from database import SessionLocal
        from models import EmailFetchLog
        db = SessionLocal()
        try:
            last_log = db.query(EmailFetchLog).order_by(EmailFetchLog.fetch_time.desc()).first()
            return last_log.fetch_time.isoformat() if last_log else None
        finally:
            db.close()
    except Exception:
        return None


def get_scheduler_status() -> dict:
    """获取调度器状态"""
    global _scheduler

    last_time = _get_last_fetch_time()

    if _scheduler is None:
        return {
            "running": False,
            "last_fetch_time": last_time,
            "next_fetch_time": None,
            "fetch_interval_minutes": settings.EMAIL_FETCH_INTERVAL,
        }

    job = _scheduler.get_job("email_fetch")
    next_run = job.next_run_time.isoformat() if job and job.next_run_time else None

    return {
        "running": _scheduler.running,
        "last_fetch_time": last_time,
        "next_fetch_time": next_run,
        "fetch_interval_minutes": settings.EMAIL_FETCH_INTERVAL,
    }
