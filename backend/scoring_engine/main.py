"""AI简历智能打分引擎 — 入口模块

支持两种调用方式：
1. 作为Python模块被系统后端 import 调用
2. 命令行独立运行

LLM 模型通过 .env 配置，支持任意 OpenAI 兼容协议的大模型。
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings
from scoring_engine.paddleocr_vl_wrapper import parse_resume_to_markdown
from scoring_engine.llm_api import extract_info_and_ability, calculate_job_match_score, extract_name_only

logger = logging.getLogger("scoring_engine")

# prompt 版本号：每次修改打分 prompt 时递增，用于追踪不同版本的打分质量
SCORE_VERSION = "v2.2"  # v2.2: 收紧匹配分评分标准 + 综合分权重调整(能力0.7+匹配0.3) + depth权重提升

# 直接解析文本的最小可用长度，低于此值视为解析失败（扫描版/图片版文档），改走 OCR
_MIN_TEXT_LENGTH = 200


def analyze_resume(
    resume_path: str,
    jd_text: str,
    focus_points: str = "",
    resume_markdown: str | None = None,
    paddle_ocr_url: str | None = None,
    paddle_ocr_token: str | None = None,
    llm_base_url: str | None = None,
    llm_api_key: str | None = None,
    llm_model: str | None = None,
) -> dict | None:
    """完整分析一份简历，返回标准化 JSON 结果。"""
    ocr_url = paddle_ocr_url or settings.PADDLE_OCR_API_URL
    ocr_token = paddle_ocr_token or settings.PADDLE_OCR_TOKEN
    base_url = llm_base_url or settings.LLM_BASE_URL
    api_key = llm_api_key or settings.LLM_API_KEY
    model = llm_model or settings.LLM_MODEL

    if not api_key:
        logger.error("LLM API Key 未配置（请设置 LLM_API_KEY 或 ZHIPU_API_KEY 环境变量）")
        return None

    # LLM 调用参数
    temperature = settings.LLM_TEMPERATURE
    max_tokens = settings.LLM_MAX_TOKENS
    top_p = settings.LLM_TOP_P

    try:
        if not resume_markdown:
            suffix = Path(resume_path).suffix.lower()
            # docx 是结构化文本，直接解析比 OCR 更快更准；解析结果过短时再回退到 OCR
            if suffix == ".docx":
                logger.info("直接解析 docx 文本: %s", resume_path)
                resume_markdown = _fallback_text_extraction(resume_path)
                if len(resume_markdown) < _MIN_TEXT_LENGTH:
                    logger.warning("docx 直接解析仅得到 %d 字，回退到 PaddleOCR", len(resume_markdown))
                    resume_markdown = ""

            if not resume_markdown:
                if ocr_url and ocr_token:
                    logger.info("调用 PaddleOCR 解析简历: %s", resume_path)
                    resume_markdown = parse_resume_to_markdown(resume_path, ocr_url, ocr_token)
                else:
                    logger.warning("PaddleOCR 未配置，尝试直接提取文本")
                    resume_markdown = _fallback_text_extraction(resume_path)

        if not resume_markdown:
            logger.error("简历解析结果为空")
            return None

        logger.info("调用LLM提取基础信息+计算能力得分 (model=%s)", model)
        info_ability = extract_info_and_ability(base_url, api_key, model, resume_markdown,
                                                temperature, max_tokens, top_p)

        # OCR 有时会漏掉页眉里的姓名，用本地直接提取的文本再补一次
        if info_ability.get("name", "未知") in ("", "未知", None):
            local_text = _fallback_text_extraction(resume_path)
            if local_text.strip():
                recovered = extract_name_only(base_url, api_key, model, local_text)
                if recovered:
                    logger.info("从本地文本补全姓名: %s", recovered)
                    info_ability["name"] = recovered

        logger.info("调用LLM计算岗位匹配度 (model=%s)", model)
        match_result = calculate_job_match_score(base_url, api_key, model,
                                                 resume_markdown, jd_text, focus_points,
                                                 temperature, max_tokens, top_p)

        # 计算综合分数：能力得分 × 能力权重 + 匹配度 × (1 - 能力权重)
        ability_score = info_ability.get("ability_score", 0)
        job_match_score = match_result.get("job_match_score", 0)
        w = settings.SCORE_WEIGHT_ABILITY
        combined_score = int(ability_score * w + job_match_score * (1 - w))

        # 根据综合分数确定优先级和建议
        if combined_score >= settings.PRIORITY_THRESHOLD_SUPER_HIGH:
            candidate_priority = "超高"
            suggestion = "强烈推荐"
        elif combined_score >= settings.PRIORITY_THRESHOLD_HIGH:
            candidate_priority = "高"
            suggestion = "推荐"
        elif combined_score >= settings.PRIORITY_THRESHOLD_MEDIUM:
            candidate_priority = "中"
            suggestion = "可考虑"
        else:
            candidate_priority = "低"
            suggestion = "不推荐"

        result = {
            "name": info_ability.get("name", "未知"),
            "job_match_score": job_match_score,
            "job_match_reason": match_result.get("job_match_reason", ""),
            "ability_score": ability_score,
            "ability_reason": info_ability.get("ability_reason", ""),
            "combined_score": combined_score,
            "school_level": info_ability.get("school_level", ""),
            "candidate_priority": candidate_priority,
            "suggestion": suggestion,
            "education": info_ability.get("education", []),
            "work_experience": info_ability.get("work_experience", []),
            "_resume_markdown": resume_markdown,
            "score_version": SCORE_VERSION,
        }

        logger.info("打分完成: %s | 匹配=%s | 能力=%s | 综合=%s | 建议=%s",
                    result["name"], result["job_match_score"], result["ability_score"],
                    result["combined_score"], result["suggestion"])
        return result

    except Exception as e:
        logger.error("简历分析异常: %s", e, exc_info=True)
        return None


def _fallback_text_extraction(file_path: str) -> str:
    """PaddleOCR 不可用时的回退文本提取"""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(file_path)
            texts = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    texts.append(text)
            return "\n\n".join(texts)
        except Exception as e:
            logger.error("PDF文本提取失败: %s", e)
            return ""
    elif suffix in (".docx", ".doc"):
        try:
            from docx import Document
            doc = Document(file_path)
            blocks = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            # 简历常用表格排版，段落里取不到内容，必须遍历表格单元格
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells if c.text.strip()]
                    # 同一行的合并单元格会重复出现，去重后再拼接
                    deduped = list(dict.fromkeys(cells))
                    if deduped:
                        blocks.append(" | ".join(deduped))
            return "\n\n".join(blocks)
        except Exception as e:
            logger.error("DOCX文本提取失败: %s", e)
            return ""
    else:
        logger.warning("不支持直接提取文本的文件格式: %s", suffix)
        return ""


def main():
    parser = argparse.ArgumentParser(description="AI简历智能打分引擎")
    parser.add_argument("--resume", required=True, help="简历文件路径")
    parser.add_argument("--jd", required=True, help="岗位JD文件路径")
    parser.add_argument("--focus", default="", help="额外关注点")
    parser.add_argument("--ocr-url", default=None, help="PaddleOCR API URL")
    parser.add_argument("--ocr-token", default=None, help="PaddleOCR Token")
    parser.add_argument("--llm-base-url", default=None, help="LLM API Base URL")
    parser.add_argument("--llm-api-key", default=None, help="LLM API Key")
    parser.add_argument("--llm-model", default=None, help="LLM Model Name")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")

    jd_path = Path(args.jd)
    if not jd_path.exists():
        print(f"错误：JD文件不存在: {args.jd}")
        sys.exit(1)
    jd_text = jd_path.read_text(encoding="utf-8")

    if not Path(args.resume).exists():
        print(f"错误：简历文件不存在: {args.resume}")
        sys.exit(1)

    result = analyze_resume(
        resume_path=args.resume, jd_text=jd_text, focus_points=args.focus,
        paddle_ocr_url=args.ocr_url, paddle_ocr_token=args.ocr_token,
        llm_base_url=args.llm_base_url, llm_api_key=args.llm_api_key, llm_model=args.llm_model,
    )

    if result:
        output = {k: v for k, v in result.items() if not k.startswith("_")}
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print("简历分析失败")
        sys.exit(1)


if __name__ == "__main__":
    main()
