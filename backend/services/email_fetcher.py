"""IMAP 邮件拉取服务 — 定时从QQ邮箱下载简历附件"""

import email
import imaplib
import json
import logging
import os
import re
import threading
from datetime import datetime, timezone, timedelta
from email.header import decode_header
from pathlib import Path
from sqlalchemy.orm import Session
from config import settings
from database import SessionLocal
from models import Candidate, Position, EmailFetchLog
from utils.city import extract_city_from_filename

logger = logging.getLogger("email_fetcher")

# 支持的简历附件后缀
RESUME_EXTENSIONS = {".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png"}

_fetch_lock = threading.Lock()


def _decode_mime_str(s: str) -> str:
    """解码MIME编码的字符串（如邮件主题）"""
    if not s:
        return ""
    parts = decode_header(s)
    decoded = []
    for part, charset in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def _save_attachment(part, save_dir: Path) -> tuple[str, str] | None:
    """保存邮件附件，返回 (保存路径, 原始文件名) 或 None"""
    filename = part.get_filename()
    if not filename:
        return None

    filename = _decode_mime_str(filename)
    # 清除文件名中的非法字符
    filename = re.sub(r'[\\/:*?"<>|]', '', filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in RESUME_EXTENSIONS:
        return None

    # 避免文件名冲突
    save_path = save_dir / filename
    if save_path.exists():
        stem = Path(filename).stem
        timestamp = datetime.now().strftime("%H%M%S")
        filename = f"{stem}_{timestamp}{suffix}"
        save_path = save_dir / filename

    save_dir.mkdir(parents=True, exist_ok=True)
    with open(save_path, "wb") as f:
        f.write(part.get_payload(decode=True))

    return str(save_path), filename


def _extract_attachments_from_msg(msg, save_dir: Path) -> list[tuple[str, str, str]]:
    """从邮件中提取简历附件，支持递归解析 .eml 嵌套邮件。
    返回列表，每项为 (保存路径, 原始文件名, 用于岗位匹配的subject)。
    """
    results = []
    subject = _decode_mime_str(msg.get("Subject", ""))

    if not msg.is_multipart():
        return results

    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        if part.get("Content-Disposition") is None:
            continue

        filename = part.get_filename()
        if not filename:
            continue

        decoded_name = _decode_mime_str(filename)
        cleaned_name = re.sub(r'[\\/:*?"<>|]', '', decoded_name)

        # 如果是 .eml 附件，递归解析内部邮件
        if cleaned_name.lower().endswith(".eml"):
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            try:
                inner_msg = email.message_from_bytes(payload)
                inner_results = _extract_attachments_from_msg(inner_msg, save_dir)
                results.extend(inner_results)
            except Exception as e:
                logger.warning(f"解析嵌套 .eml 附件失败 [{cleaned_name}]: {e}")
            continue

        # 普通简历附件
        result = _save_attachment(part, save_dir)
        if result:
            results.append((result[0], result[1], subject))

    return results


def _process_single_email(
    mail_conn: imaplib.IMAP4_SSL,
    email_uid: str,
    db: Session,
) -> dict:
    """处理单封邮件，返回处理结果"""
    uid_str = email_uid.decode() if isinstance(email_uid, bytes) else str(email_uid)

    # 检查是否已处理
    existing = db.query(EmailFetchLog).filter(EmailFetchLog.email_uid == uid_str).first()
    if existing:
        return {"uid": uid_str, "status": "skipped", "reason": "already_processed"}

    # 获取邮件内容
    _, msg_data = mail_conn.uid("fetch", email_uid, "(RFC822)")
    if not msg_data or not msg_data[0]:
        return {"uid": uid_str, "status": "failed", "reason": "fetch_failed"}

    raw_email = msg_data[0][1]
    msg = email.message_from_bytes(raw_email)
    subject = _decode_mime_str(msg.get("Subject", ""))

    # 提取附件（支持递归解析 .eml 嵌套邮件）
    date_str = datetime.now().strftime("%Y%m%d")
    save_dir = Path(settings.RESUME_STORAGE_PATH) / date_str
    attachments = _extract_attachments_from_msg(msg, save_dir)

    if not attachments:
        log = EmailFetchLog(
            email_uid=uid_str, subject=subject, status="no_attachment",
            attachment_count=0,
        )
        db.add(log)
        db.commit()
        return {"uid": uid_str, "status": "no_attachment", "subject": subject}

    # 岗位匹配
    from services.position_matcher import match_position_from_subject

    created_candidates = []
    for file_path, original_filename, att_subject in attachments:
        # 优先用附件自身的subject（来自嵌套.eml），否则用外层邮件subject
        match_subject = att_subject or subject
        matched_position = match_position_from_subject(match_subject, db)

        # 生成候选人唯一标识：单附件用uid，多附件用uid_文件名
        candidate_uid = uid_str if len(attachments) == 1 else f"{uid_str}_{original_filename}"

        # 检查是否已存在相同email_uid的候选人（去重）
        existing_candidate = db.query(Candidate).filter(
            Candidate.email_uid == candidate_uid
        ).first()
        if existing_candidate:
            logger.info(f"跳过重复候选人: email_uid={candidate_uid}, 已存在ID={existing_candidate.id}")
            continue

        candidate = Candidate(
            name="未知",
            resume_file_path=file_path,
            original_filename=original_filename,
            email_subject=match_subject,
            email_uid=candidate_uid,
            position_id=matched_position.id if matched_position else None,
            expected_city=extract_city_from_filename(original_filename),
        )
        db.add(candidate)
        db.flush()
        created_candidates.append(candidate.id)

    # 记录日志
    log = EmailFetchLog(
        email_uid=uid_str, subject=subject, status="success",
        attachment_count=len(attachments),
    )
    db.add(log)
    db.commit()

    # 触发AI打分
    for cid in created_candidates:
        _trigger_scoring(cid, db)

    return {
        "uid": uid_str, "status": "success", "subject": subject,
        "attachments": len(attachments), "candidates": created_candidates,
    }


def _trigger_scoring(candidate_id: int, db: Session, user_id: int = None):
    """为候选人触发AI打分，user_id 用于推送重复提醒"""
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if not candidate:
        return

    if candidate.scored_at:
        return  # 已打分

    if not candidate.position_id:
        logger.warning(f"候选人 {candidate_id} 无匹配岗位，跳过打分")
        return

    try:
        from scoring_engine.main import analyze_resume

        pos = candidate.position
        jd_text = pos.title + "\n" + pos.description
        result = analyze_resume(
            resume_path=candidate.resume_file_path,
            jd_text=jd_text,
            focus_points=pos.focus_points or "",
        )

        if not result:
            logger.error(f"AI打分返回空结果 candidate_id={candidate_id}")
            return

        # 获取新姓名和学校
        new_name = result.get("name", "未知")
        new_education = result.get("education", [])
        new_schools = [edu.get("school", "") for edu in new_education if edu.get("school")]
        new_school_str = new_schools[0] if new_schools else ""

        # 查重：检查同一岗位下是否有相同姓名+学校的候选人
        if new_name != "未知" and new_school_str:
            existing = db.query(Candidate).filter(
                Candidate.position_id == candidate.position_id,
                Candidate.name == new_name,
                Candidate.id != candidate_id,
            ).all()
            # 进一步检查学校是否匹配
            for ex in existing:
                ex_edu = json.loads(ex.education_json) if ex.education_json else []
                ex_schools = [e.get("school", "") for e in ex_edu if e.get("school")]
                if ex_schools and ex_schools[0] == new_school_str:
                    # 发现重复，标记候选人
                    candidate.name = new_name
                    candidate.education_json = json.dumps(new_education, ensure_ascii=False)
                    candidate.work_experience_json = json.dumps(result.get("work_experience", []), ensure_ascii=False)
                    candidate.scored_at = datetime.now(timezone(timedelta(hours=8)))
                    db.commit()
                    
                    logger.warning(f"候选人重复: candidate_id={candidate_id} 与 {ex.id} 姓名学校相同 (姓名={new_name}, 学校={new_school_str})")
                    
                    # 通过 SSE 推送重复提醒
                    if user_id:
                        from services.event_bus import event_bus
                        event_bus.publish(user_id, "duplicate_candidate", {
                            "candidate_id": candidate_id,
                            "name": new_name,
                            "school": new_school_str,
                            "existing_id": ex.id,
                            "position_id": candidate.position_id,
                        })
                    return

        # 更新候选人信息
        candidate.name = new_name
        resume_md = result.get("_resume_markdown", "")
        if resume_md:
            candidate.resume_markdown = resume_md

        candidate.job_match_score = result.get("job_match_score")
        candidate.job_match_reason = result.get("job_match_reason")
        candidate.ability_score = result.get("ability_score")
        candidate.ability_reason = result.get("ability_reason")
        candidate.school_level = result.get("school_level")
        candidate.candidate_priority = result.get("candidate_priority")
        candidate.suggestion = result.get("suggestion")
        candidate.education_json = json.dumps(new_education, ensure_ascii=False)
        candidate.work_experience_json = json.dumps(result.get("work_experience", []), ensure_ascii=False)
        candidate.scored_at = datetime.now(timezone(timedelta(hours=8)))
        candidate.score_version = result.get("score_version")

        # 重命名简历文件
        _rename_resume_file(candidate, pos.title)

        db.commit()
        logger.info(f"AI打分完成 candidate_id={candidate_id}, name={candidate.name}")

    except Exception as e:
        logger.error(f"AI打分异常 candidate_id={candidate_id}: {e}")
        db.rollback()


def _rename_resume_file(candidate: Candidate, pos_title: str):
    """AI打分完成后，将简历文件重命名为 岗位名_地点_姓名.ext"""
    try:
        old_path = Path(candidate.resume_file_path)
        if not old_path.exists():
            return

        name = candidate.name or "未知"
        suffix = old_path.suffix
        orig = candidate.original_filename or old_path.name

        # 从原始文件名/邮件主题提取地点
        location = ""
        subject = candidate.email_subject or ""
        m = re.search(r"【[^_]+_([^_]+?)_\d", orig)
        if not m:
            m = re.search(r"【[^_]+_([^_]+?)_\d", subject)
        if m:
            location = m.group(1)

        parts = []
        if pos_title:
            parts.append(pos_title)
        if location:
            parts.append(location)
        parts.append(name)
        new_name = "_".join(parts) + suffix
        new_name = re.sub(r'[\\/:*?"<>|]', '', new_name)

        new_path = old_path.parent / new_name
        if new_path == old_path:
            return
        if new_path.exists():
            stem = new_path.stem
            ts = datetime.now().strftime("%H%M%S")
            new_name = f"{stem}_{ts}{suffix}"
            new_path = old_path.parent / new_name

        old_path.rename(new_path)
        candidate.resume_file_path = str(new_path)
        candidate.original_filename = new_name
        logger.info(f"简历文件重命名: {old_path.name} -> {new_name}")
    except Exception as e:
        logger.warning(f"简历重命名失败 candidate_id={candidate.id}: {e}")


def fetch_emails(db: Session | None = None) -> dict:
    """执行一次邮件拉取任务"""
    if not _fetch_lock.acquire(blocking=False):
        return {"message": "拉取任务正在执行中", "fetched_count": 0}

    own_session = db is None
    if own_session:
        db = SessionLocal()

    try:
        if not settings.IMAP_USER or not settings.IMAP_PASSWORD:
            logger.warning("IMAP配置不完整，跳过邮件拉取")
            return {"message": "IMAP配置不完整", "fetched_count": 0}

        logger.info(f"开始拉取邮件 from {settings.IMAP_USER}")
        mail = imaplib.IMAP4_SSL(settings.IMAP_HOST, settings.IMAP_PORT)
        try:
            mail.login(settings.IMAP_USER, settings.IMAP_PASSWORD)
            mail.select("INBOX")

            # 搜索未读邮件
            _, data = mail.uid("search", None, "UNSEEN")
            if not data or not data[0]:
                return {"message": "没有新邮件", "fetched_count": 0}

            uids = data[0].split()
            logger.info(f"发现 {len(uids)} 封未读邮件")

            results = []
            for uid in uids:
                try:
                    result = _process_single_email(mail, uid, db)
                    results.append(result)
                except Exception as e:
                    uid_s = uid.decode() if isinstance(uid, bytes) else str(uid)
                    logger.error(f"处理邮件 UID={uid_s} 失败: {e}")
                    db.rollback()
                    # 记录失败日志，防止邮件被标记已读后无法重新处理
                    try:
                        fail_log = EmailFetchLog(
                            email_uid=uid_s, subject="", status="failed",
                            attachment_count=0, error_message=str(e)[:500],
                        )
                        db.add(fail_log)
                        db.commit()
                    except Exception:
                        db.rollback()
                    results.append({"uid": uid_s, "status": "failed", "reason": str(e)})

            success_count = sum(1 for r in results if r.get("status") == "success")
            return {
                "message": f"拉取完成，成功处理 {success_count}/{len(uids)} 封邮件",
                "fetched_count": success_count,
                "details": results,
            }
        finally:
            try:
                mail.logout()
            except Exception:
                pass

    except imaplib.IMAP4.error as e:
        logger.error(f"IMAP连接错误: {e}")
        return {"message": f"IMAP连接错误: {e!s}", "fetched_count": 0}
    except Exception as e:
        logger.error(f"邮件拉取异常: {e}")
        return {"message": f"拉取异常: {e!s}", "fetched_count": 0}
    finally:
        if own_session:
            db.close()
        _fetch_lock.release()


def retry_failed_scoring(db: Session | None = None) -> dict:
    """重试所有打分失败的候选人（scored_at 为空且有匹配岗位的）"""
    own_session = db is None
    if own_session:
        db = SessionLocal()

    try:
        candidates = (
            db.query(Candidate)
            .filter(Candidate.scored_at.is_(None), Candidate.position_id.isnot(None))
            .all()
        )
        if not candidates:
            return {"message": "没有需要重试的候选人", "retry_count": 0}

        logger.info(f"发现 {len(candidates)} 个未打分候选人，开始重试")
        success = 0
        for c in candidates:
            _trigger_scoring(c.id, db)
            if c.scored_at is not None:
                success += 1

        logger.info(f"重试打分完成: {success}/{len(candidates)} 成功")
        return {"message": f"重试完成，{success}/{len(candidates)} 成功", "retry_count": success}
    finally:
        if own_session:
            db.close()


def fetch_emails_now(db: Session) -> dict:
    """手动触发立即拉取（由API调用）"""
    return fetch_emails(db)
