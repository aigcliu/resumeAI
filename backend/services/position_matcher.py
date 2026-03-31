"""邮件主题 -> 岗位名称模糊匹配（只返回最佳匹配的一个岗位）"""

import re
import logging
from sqlalchemy.orm import Session
from models import Position, Candidate

logger = logging.getLogger("position_matcher")


def match_position_from_subject(subject: str, db: Session) -> Position | None:
    """
    从邮件主题中提取关键词，与系统中所有 active 状态的岗位标题做模糊匹配。
    只返回匹配度最高的一个岗位，无匹配返回 None。
    """
    if not subject:
        return None

    active_positions = db.query(Position).filter(Position.status == "active").all()
    if not active_positions:
        return None

    cleaned = subject.strip()

    # 按匹配优先级排序：完整匹配 > 去符号匹配 > 关键词匹配
    # 同级别中取标题最长的（更精确的岗位）
    best = None
    best_priority = 0
    best_len = 0

    # 去除空格和特殊符号（&、/、-、· 等），只保留中文、字母、数字、括号
    _strip_re = re.compile(r'[^\u4e00-\u9fa5a-zA-Z0-9（）()]')

    for pos in active_positions:
        title = pos.title.strip()
        priority = 0

        # 策略1: 主题中直接包含完整岗位名
        if title in cleaned:
            priority = 3
        else:
            # 策略2: 去除特殊符号后匹配
            title_norm = _strip_re.sub('', title)
            cleaned_norm = _strip_re.sub('', cleaned)
            if title_norm in cleaned_norm:
                priority = 2
            else:
                # 策略3: 关键词匹配（提取中文+字母词段）
                keywords = re.findall(r'[\u4e00-\u9fa5a-zA-Z]{2,}', title)
                cleaned_norm_kw = _strip_re.sub('', cleaned)
                if keywords and all(kw in cleaned_norm_kw for kw in keywords):
                    priority = 1

        if priority > 0 and (priority > best_priority or (priority == best_priority and len(title) > best_len)):
            best = pos
            best_priority = priority
            best_len = len(title)

    return best


def backfill_unmatched_candidates(position: Position, db: Session) -> list[int]:
    """
    新岗位创建后，扫描所有 position_id=None 的候选人，
    用邮件主题匹配该岗位，匹配上的关联并触发打分。
    返回匹配到的候选人 ID 列表。
    """
    unmatched = db.query(Candidate).filter(Candidate.position_id.is_(None)).all()
    if not unmatched:
        return []

    title = position.title.strip()
    _strip_re = re.compile(r'[^\u4e00-\u9fa5a-zA-Z0-9（）()]')
    title_norm = _strip_re.sub('', title)
    keywords = re.findall(r'[\u4e00-\u9fa5a-zA-Z]{2,}', title)

    matched_ids = []
    for c in unmatched:
        subject = (c.email_subject or "").strip()
        if not subject:
            continue

        matched = False
        if title in subject:
            matched = True
        else:
            subject_norm = _strip_re.sub('', subject)
            if title_norm in subject_norm:
                matched = True
            elif keywords and all(kw in subject_norm for kw in keywords):
                matched = True

        if matched:
            c.position_id = position.id
            matched_ids.append(c.id)
            logger.info(f"回溯匹配: candidate_id={c.id} name={c.name} -> position={position.title}")

    if matched_ids:
        db.commit()

        # 触发打分
        from services.email_fetcher import _trigger_scoring
        for cid in matched_ids:
            _trigger_scoring(cid, db)

    return matched_ids
