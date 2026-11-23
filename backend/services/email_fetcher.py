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
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

import requests
from sqlalchemy.orm import Session
from config import settings
from database import SessionLocal
from models import Candidate, Position, EmailFetchLog
from utils.city import extract_city_from_filename, extract_candidate_no_from_filename, extract_name_from_filename
from utils.contact import extract_phone_from_text, extract_email_from_text

logger = logging.getLogger("email_fetcher")

# 支持的简历附件后缀
RESUME_EXTENSIONS = {".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png"}

_fetch_lock = threading.Lock()
_PROCESS_TIMEOUT = 120
# IMAP socket 超时（秒）——防止 QQ 服务器中途停止响应时 recv() 永久阻塞、拖死定时任务
_IMAP_TIMEOUT = 30
# 处理失败（含超时）的邮件最多重试次数，超过后彻底放弃，避免每轮拉取反复卡在同一封邮件
_MAX_FETCH_RETRIES = 3


class _EmailProcessTimeout(Exception):
    pass


def _process_with_timeout(mail, uid, db):
    """在子线程中处理单封邮件，超时则抛出异常"""
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_process_single_email, mail, uid, db)
        try:
            return future.result(timeout=_PROCESS_TIMEOUT)
        except TimeoutError:
            raise _EmailProcessTimeout()


def _extract_name_from_subject(subject: str) -> str | None:
    """从邮件主题中提取候选人姓名。
    Boss直聘格式: '姓名 | 27年应届生，应聘 ...'
    通用格式: '姓名-岗位名' 或 '岗位名-姓名'
    """
    if not subject:
        return None
    # Boss直聘: "姓名 | ..."
    m = re.match(r"^(.+?)\s*[|｜]", subject)
    if m:
        name = m.group(1).strip()
        # 过滤无效姓名
        if name and name not in ("求职者",) and len(name) <= 10:
            return name
    return None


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


def _extract_qq_big_attachments(msg, save_dir: Path) -> list[tuple[str, str, str]]:
    """从邮件正文中提取QQ邮箱超大附件下载链接并下载文件。
    返回列表，每项为 (保存路径, 原始文件名, subject)。
    """
    subject = _decode_mime_str(msg.get("Subject", ""))
    results = []

    # 收集 text/plain 和 text/html 正文
    body_parts = []
    for part in msg.walk():
        ct = part.get_content_type()
        if ct in ("text/plain", "text/html"):
            payload = part.get_payload(decode=True)
            if payload:
                charset = part.get_content_charset() or "utf-8"
                body_parts.append(payload.decode(charset, errors="replace"))

    full_body = "\n".join(body_parts)
    if "mail.qq.com/ftn/download" not in full_body:
        return results

    # 从 HTML 中提取：<a ...>文件名.pdf</a> 紧邻的 downloadlink 或 href
    # 模式1：qqmailbgattach span 的 downloadlink 属性 + 内部 <a> 文本为文件名
    pattern_html = re.compile(
        r'downloadlink="(https?://[^"]*mail\.qq\.com/ftn/download[^"]*)"[^>]*>\s*'
        r'<a[^>]*>([^<]+\.\w{2,5})</a>',
        re.IGNORECASE,
    )
    # 模式2：纯文本中 "文件名.ext\n...下载页面\n：https://...ftn/download..."
    pattern_text = re.compile(
        r'([^\s/\\]+\.(?:pdf|docx?|jpe?g|png))\s.*?'
        r'(https?://[^\s]*mail\.qq\.com/ftn/download[^\s]*)',
        re.IGNORECASE | re.DOTALL,
    )

    seen_urls = set()
    matches = []
    for m in pattern_html.finditer(full_body):
        url, filename = m.group(1), m.group(2).strip()
        if url not in seen_urls:
            seen_urls.add(url)
            matches.append((url, filename))
    if not matches:
        for m in pattern_text.finditer(full_body):
            filename, url = m.group(1).strip(), m.group(2).strip()
            if url not in seen_urls:
                seen_urls.add(url)
                matches.append((url, filename))

    for download_url, filename in matches:
        suffix = Path(filename).suffix.lower()
        if suffix not in RESUME_EXTENSIONS:
            continue

        # 将 func=3（下载页面）改为 func=4（直接下载）
        direct_url = re.sub(r'func=\d+', 'func=4', download_url)

        try:
            resp = requests.get(direct_url, timeout=60, stream=True)
            if resp.status_code != 200:
                logger.warning(f"QQ超大附件下载失败 [{filename}]: HTTP {resp.status_code}")
                continue

            ct = resp.headers.get("Content-Type", "")
            if "text/html" in ct:
                logger.warning(f"QQ超大附件返回HTML而非文件 [{filename}]，可能已过期")
                continue

            # 尝试从 Content-Disposition 获取更准确的文件名
            cd = resp.headers.get("Content-Disposition", "")
            cd_match = re.search(r"filename\*=utf-8''(.+?)(?:;|$)", cd)
            if cd_match:
                from urllib.parse import unquote
                filename = unquote(cd_match.group(1))

            filename = re.sub(r'[\\/:*?"<>|]', '', filename)
            save_dir.mkdir(parents=True, exist_ok=True)
            save_path = save_dir / filename
            if save_path.exists():
                stem = Path(filename).stem
                timestamp = datetime.now().strftime("%H%M%S")
                filename = f"{stem}_{timestamp}{suffix}"
                save_path = save_dir / filename

            with open(save_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)

            logger.info(f"QQ超大附件下载成功: {filename} ({save_path.stat().st_size} bytes)")
            results.append((str(save_path), filename, subject))

        except Exception as e:
            logger.error(f"QQ超大附件下载异常 [{filename}]: {e}")

    return results


def _process_single_email(
    mail_conn: imaplib.IMAP4_SSL,
    email_uid: str,
    db: Session,
) -> dict:
    """处理单封邮件，返回处理结果"""
    uid_str = email_uid.decode() if isinstance(email_uid, bytes) else str(email_uid)

    # 检查是否已处理：success/no_attachment 视为完成直接跳过；
    # failed（含超时）允许有限次重试，超过 _MAX_FETCH_RETRIES 才彻底放弃
    logs = db.query(EmailFetchLog).filter(EmailFetchLog.email_uid == uid_str).all()
    if logs:
        if any(l.status in ("success", "no_attachment") for l in logs):
            return {"uid": uid_str, "status": "skipped", "reason": "already_processed"}
        failed_count = sum(1 for l in logs if l.status == "failed")
        if failed_count >= _MAX_FETCH_RETRIES:
            return {"uid": uid_str, "status": "skipped", "reason": "max_retries_reached"}
        logger.info(f"邮件 UID={uid_str} 之前处理失败 {failed_count} 次，重试中")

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

    # 没有标准附件时，尝试解析QQ邮箱超大附件下载链接
    if not attachments:
        attachments = _extract_qq_big_attachments(msg, save_dir)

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

        # 校招简历编号全局唯一，已存在则跳过（同一份简历可能多渠道到达）
        candidate_no = extract_candidate_no_from_filename(original_filename)
        if candidate_no:
            dup_no = db.query(Candidate).filter(Candidate.candidate_no == candidate_no).first()
            if dup_no:
                logger.info(f"跳过重复编号候选人: candidate_no={candidate_no}, 已存在ID={dup_no.id}")
                continue

        candidate = Candidate(
            name="未知",
            candidate_no=candidate_no or None,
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

    # 通知岗位创建者有新简历到达
    notified_creators = set()
    for cid in created_candidates:
        c = db.query(Candidate).filter(Candidate.id == cid).first()
        if c and c.position_id:
            pos = db.query(Position).filter(Position.id == c.position_id).first()
            if pos and pos.created_by and pos.created_by not in notified_creators:
                notified_creators.add(pos.created_by)
                from services.notification_service import send_notification
                send_notification(
                    db, pos.created_by,
                    title="新简历到达",
                    content=f"岗位「{pos.title}」收到新简历",
                    link=f"/positions/{pos.id}/candidates",
                )
    if notified_creators:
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
        # 已有解析结果时直接复用，避免重新打分被 OCR 服务波动/排队拖住
        cached_markdown = (candidate.resume_markdown or "").strip() or None
        if cached_markdown:
            logger.info(f"复用已有简历解析结果 candidate_id={candidate_id} ({len(cached_markdown)} 字)")
        result = analyze_resume(
            resume_path=candidate.resume_file_path,
            jd_text=jd_text,
            focus_points=pos.focus_points or "",
            resume_markdown=cached_markdown,
        )

        if not result:
            logger.error(f"AI打分返回空结果 candidate_id={candidate_id}")
            return

        # 获取新姓名和学校
        new_name = result.get("name", "未知")
        # fallback: 若 LLM 未识别姓名，尝试从邮件主题提取（Boss直聘格式："姓名 | ..."）
        if (not new_name or new_name == "未知") and candidate.email_subject:
            fallback_name = _extract_name_from_subject(candidate.email_subject)
            if fallback_name:
                new_name = fallback_name
                logger.info(f"candidate_id={candidate_id} 从邮件主题提取姓名: {fallback_name}")
        # fallback: 校招简历正文常被匿名化，姓名只在文件名里（编号-姓名-...）
        if (not new_name or new_name == "未知") and candidate.original_filename:
            fallback_name = extract_name_from_filename(candidate.original_filename)
            if fallback_name:
                new_name = fallback_name
                logger.info(f"candidate_id={candidate_id} 从文件名提取姓名: {fallback_name}")
        new_education = result.get("education", [])
        new_schools = [edu.get("school", "") for edu in new_education if edu.get("school")]
        new_school_str = new_schools[0] if new_schools else ""
        resume_md_for_contact = result.get("_resume_markdown", "") or cached_markdown or ""
        new_phone = extract_phone_from_text(resume_md_for_contact)
        new_email = extract_email_from_text(resume_md_for_contact)

        # 查重：同名候选人不代表同一个人（编号不同本就可能是两个人），必须靠手机号/邮箱这类唯一标识确认。
        # 手机号和邮箱都提不到时，才退回姓名+第一学历学校兜底判断。命中后仍照常打分，只做标记——
        # 避免同一人分数不一致时反而无法对比，也避免候选人卡在空白打分状态
        duplicate_of_id = None
        if new_name != "未知":
            same_name = db.query(Candidate).filter(
                Candidate.position_id == candidate.position_id,
                Candidate.name == new_name,
                Candidate.id != candidate_id,
            ).all()
            for ex in same_name:
                if new_phone and ex.phone and new_phone == ex.phone:
                    matched_by = f"手机号={new_phone}"
                elif new_email and ex.email and new_email == ex.email:
                    matched_by = f"邮箱={new_email}"
                elif not (new_phone or ex.phone or new_email or ex.email) and new_school_str:
                    # 双方联系方式都缺失时，才用姓名+学校兜底（弱匹配，可能误判同名不同人）
                    ex_edu = json.loads(ex.education_json) if ex.education_json else []
                    ex_schools = [e.get("school", "") for e in ex_edu if e.get("school")]
                    if not (ex_schools and ex_schools[0] == new_school_str):
                        continue
                    matched_by = f"姓名+学校兜底={new_school_str}"
                else:
                    continue
                duplicate_of_id = ex.id
                logger.warning(f"候选人疑似重复投递: candidate_id={candidate_id} 与 {ex.id} 判定依据: {matched_by}，仍照常打分")
                if user_id:
                    from services.event_bus import event_bus
                    event_bus.publish(user_id, "duplicate_candidate", {
                        "candidate_id": candidate_id,
                        "name": new_name,
                        "school": new_school_str,
                        "existing_id": ex.id,
                        "position_id": candidate.position_id,
                    })
                break

        # 更新候选人信息
        candidate.name = new_name
        candidate.phone = new_phone or candidate.phone
        candidate.email = new_email or candidate.email
        candidate.duplicate_of_id = duplicate_of_id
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

        # 通知岗位创建者 AI 评分完成
        if pos.created_by:
            try:
                from services.notification_service import send_notification
                send_notification(
                    db, pos.created_by,
                    title="AI评分完成",
                    content=f"候选人 {candidate.name} 评分完成，能力分 {candidate.ability_score}",
                    link=f"/positions/{pos.id}/candidates",
                )
                db.commit()
            except Exception:
                pass  # 通知失败不影响主流程

    except Exception as e:
        logger.error(f"AI打分异常 candidate_id={candidate_id}: {e}")
        db.rollback()


def _rename_resume_file(candidate: Candidate, pos_title: str):
    """AI打分完成后重命名简历文件。
    校招简历（有编号）命名为 编号_姓名.ext，其余为 岗位名_地点_姓名.ext
    """
    try:
        old_path = Path(candidate.resume_file_path)
        if not old_path.exists():
            return

        name = candidate.name or "未知"
        suffix = old_path.suffix
        orig = candidate.original_filename or old_path.name

        if candidate.candidate_no:
            # 校招简历：保留全局唯一编号，便于与 HR 对账
            parts = [candidate.candidate_no, name]
        else:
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
        # original_filename 保留最初的文件名：里面的姓名/地点信息是重跑打分时的兜底来源，不能被覆盖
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

        def _connect():
            """建立新的 IMAP 连接并选择 INBOX（带 socket 超时，避免网络中断时永久阻塞）"""
            conn = imaplib.IMAP4_SSL(settings.IMAP_HOST, settings.IMAP_PORT, timeout=_IMAP_TIMEOUT)
            conn.login(settings.IMAP_USER, settings.IMAP_PASSWORD)
            conn.select("INBOX")
            return conn

        mail = _connect()
        try:
            # 按日期范围拉取最近 N 天的邮件（含已读），配合 EmailFetchLog 去重避免重复处理
            since_date = datetime.now() - timedelta(days=settings.EMAIL_FETCH_LOOKBACK_DAYS)
            # IMAP 日期格式必须为 DD-Mon-YYYY（英文月份缩写），避免受系统 locale 影响手动构造
            _imap_months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            since_str = f"{since_date.day:02d}-{_imap_months[since_date.month - 1]}-{since_date.year}"
            _, data = mail.uid("search", None, "SINCE", since_str)
            if not data or not data[0]:
                return {"message": "没有新邮件", "fetched_count": 0}

            uids = data[0].split()
            logger.info(f"发现最近 {settings.EMAIL_FETCH_LOOKBACK_DAYS} 天内 {len(uids)} 封邮件（含已读，将自动去重）")

            results = []
            consecutive_errors = 0
            for i, uid in enumerate(uids):
                uid_s = uid.decode() if isinstance(uid, bytes) else str(uid)
                try:
                    # 每处理 10 封邮件发送 NOOP 保活
                    if i > 0 and i % 10 == 0:
                        try:
                            mail.noop()
                        except Exception:
                            logger.info("NOOP 保活失败，重新建立连接")
                            try:
                                mail.logout()
                            except Exception:
                                pass
                            mail = _connect()

                    result = _process_with_timeout(mail, uid, db)
                    results.append(result)
                    consecutive_errors = 0
                except _EmailProcessTimeout:
                    logger.error(f"邮件 UID={uid_s} 处理超时(120s)，跳过")
                    db.rollback()
                    try:
                        fail_log = EmailFetchLog(
                            email_uid=uid_s, subject="", status="failed",
                            attachment_count=0, error_message="处理超时(120s)",
                        )
                        db.add(fail_log)
                        db.commit()
                    except Exception:
                        db.rollback()
                    results.append({"uid": uid_s, "status": "failed", "reason": "timeout"})
                except (imaplib.IMAP4.abort, imaplib.IMAP4.error, OSError, ConnectionError, BrokenPipeError) as e:
                    # 连接断开类错误：自动重连后重试一次
                    consecutive_errors += 1
                    logger.warning(f"邮件 UID={uid_s} 连接异常({consecutive_errors}次): {e}，尝试重连")
                    db.rollback()
                    try:
                        mail.logout()
                    except Exception:
                        pass

                    if consecutive_errors > 5:
                        logger.error("连续连接错误超过5次，终止本轮拉取")
                        results.append({"uid": uid_s, "status": "failed", "reason": f"连续连接错误: {e}"})
                        break

                    try:
                        mail = _connect()
                        result = _process_single_email(mail, uid, db)
                        results.append(result)
                        consecutive_errors = 0
                    except Exception as e2:
                        logger.error(f"重连后处理邮件 UID={uid_s} 仍然失败: {e2}")
                        db.rollback()
                        try:
                            fail_log = EmailFetchLog(
                                email_uid=uid_s, subject="", status="failed",
                                attachment_count=0, error_message=str(e2)[:500],
                            )
                            db.add(fail_log)
                            db.commit()
                        except Exception:
                            db.rollback()
                        results.append({"uid": uid_s, "status": "failed", "reason": str(e2)})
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
