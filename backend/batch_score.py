"""批量为所有未打分的候选人执行AI打分"""

import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import settings
from database import SessionLocal
from models import Candidate, Position
from scoring_engine.main import analyze_resume

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("batch_score")


def batch_score_all():
    db = SessionLocal()
    try:
        unscored = (
            db.query(Candidate)
            .filter(Candidate.scored_at == None, Candidate.position_id != None)
            .all()
        )
        logger.info("找到 %d 条未打分的候选人", len(unscored))

        if not unscored:
            logger.info("没有需要打分的记录")
            return

        success = 0
        failed = 0

        for idx, candidate in enumerate(unscored, 1):
            logger.info("=" * 60)
            logger.info("[%d/%d] 开始打分: candidate_id=%d, file=%s",
                        idx, len(unscored), candidate.id,
                        Path(candidate.resume_file_path).name)
            start = time.time()

            try:
                pos = candidate.position
                jd_text = pos.title + "\n" + pos.description

                result = analyze_resume(
                    resume_path=candidate.resume_file_path,
                    jd_text=jd_text,
                    focus_points=pos.focus_points or "",
                )

                if not result:
                    logger.error("打分返回空结果 candidate_id=%d", candidate.id)
                    failed += 1
                    continue

                # 更新候选人信息
                candidate.name = result.get("name", "未知")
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
                candidate.education_json = json.dumps(result.get("education", []), ensure_ascii=False)
                candidate.work_experience_json = json.dumps(result.get("work_experience", []), ensure_ascii=False)
                candidate.scored_at = datetime.now(timezone.utc)

                db.commit()
                elapsed = time.time() - start
                logger.info("打分完成: %s | 匹配=%s | 能力=%s | 用时=%.1fs",
                            candidate.name, candidate.job_match_score,
                            candidate.ability_score, elapsed)
                success += 1

            except Exception as e:
                elapsed = time.time() - start
                logger.error("打分异常 candidate_id=%d (%.1fs): %s", candidate.id, elapsed, e, exc_info=True)
                db.rollback()
                failed += 1

        logger.info("=" * 60)
        logger.info("批量打分完成: 成功=%d, 失败=%d, 总计=%d", success, failed, len(unscored))

    finally:
        db.close()


if __name__ == "__main__":
    batch_score_all()
