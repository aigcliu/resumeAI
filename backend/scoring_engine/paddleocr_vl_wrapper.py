"""PaddleOCR-VL 云端版 API 调用封装（异步 job 接口）

- 支持 PDF/JPG/PNG 直接解析
- DOCX 先转 PDF 再解析
- bearer Token 鉴权
- 异步流程：提交 job -> 轮询状态 -> 下载 jsonl 结果 -> 提取 Markdown
- 提交失败重试（最多3次），轮询带整体超时
- 输出结构化 Markdown 文本
"""

import json
import logging
import os
import time
from pathlib import Path
import requests

logger = logging.getLogger("paddleocr_vl")

MAX_RETRIES = 3       # 提交 job 的重试次数（应对 503 队列满等临时故障）
RETRY_DELAY = 5       # 提交重试基础间隔（秒），按次数递增
POLL_INTERVAL = 5     # 轮询 job 状态间隔（秒）
JOB_TIMEOUT = 300     # 单个 job 从提交到完成的最长等待（秒）


def _convert_docx_to_pdf(docx_path: str) -> str:
    """将 DOCX 文件转换为 PDF"""
    from docx import Document
    from PyPDF2 import PdfWriter

    # 简单方案：使用 python-docx 读取文本，生成临时 PDF
    # 在生产环境中建议使用 LibreOffice 命令行转换
    pdf_path = str(Path(docx_path).with_suffix(".pdf"))

    try:
        import subprocess
        # 优先尝试 LibreOffice 转换（效果最好）
        result = subprocess.run(
            ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir",
             str(Path(docx_path).parent), docx_path],
            capture_output=True, timeout=60,
        )
        if result.returncode == 0 and Path(pdf_path).exists():
            return pdf_path
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # 回退方案：直接将 DOCX 作为二进制文件发送（PaddleOCR-VL 可能支持）
    logger.warning("LibreOffice 不可用，直接使用 DOCX 文件调用 OCR")
    return docx_path


def _extract_markdown_from_jsonl(jsonl_text: str) -> str:
    """从 job 结果的 jsonl 文本中提取并拼接所有页的 Markdown。

    每行是一个 JSON：{"result": {"layoutParsingResults": [{"markdown": {"text": "..."}}, ...]}}
    """
    texts = []
    for line in jsonl_text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            result = json.loads(line).get("result", {})
        except json.JSONDecodeError:
            continue
        for res in result.get("layoutParsingResults", []):
            md_obj = res.get("markdown", {})
            text = md_obj.get("text", "") if isinstance(md_obj, dict) else str(md_obj)
            if text:
                texts.append(text)
    return "\n\n".join(texts)


def parse_resume_to_markdown(
    file_path: str,
    api_url: str,
    token: str,
    model: str | None = None,
) -> str:
    """
    调用 PaddleOCR-VL 云端版异步 job 接口解析简历文件为 Markdown 文本。

    流程：提交 job -> 轮询状态直至 done -> 下载 jsonl 结果 -> 提取 Markdown。

    Args:
        file_path: 简历文件路径（PDF/DOCX/JPG/PNG）
        api_url: PaddleOCR job 接口 URL（如 https://paddleocr.aistudio-app.com/api/v2/ocr/jobs）
        token: API Token（bearer 鉴权）
        model: OCR 模型名，默认取 settings.PADDLE_OCR_MODEL

    Returns:
        解析后的 Markdown 文本

    Raises:
        RuntimeError: API 调用失败
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    if model is None:
        try:
            from config import settings
            model = settings.PADDLE_OCR_MODEL
        except Exception:
            model = "PaddleOCR-VL-1.6"

    # DOCX 先转 PDF
    actual_path = file_path
    if path.suffix.lower() in (".docx", ".doc"):
        actual_path = _convert_docx_to_pdf(file_path)

    headers = {"Authorization": f"bearer {token}"}
    optional_payload = {
        "useDocOrientationClassify": False,
        "useDocUnwarping": False,
        "useChartRecognition": False,
    }
    data = {"model": model, "optionalPayload": json.dumps(optional_payload)}

    # 1) 提交 job（带重试，应对 503 队列满等临时故障）
    job_id = None
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(f"PaddleOCR 提交 job 第 {attempt} 次, 文件: {path.name}")
            with open(actual_path, "rb") as f:
                resp = requests.post(api_url, headers=headers, data=data,
                                     files={"file": f}, timeout=60)
            if resp.status_code == 200:
                job_id = resp.json()["data"]["jobId"]
                break
            elif resp.status_code == 401:
                raise RuntimeError("PaddleOCR Token 已过期或无效，请检查配置")
            else:
                last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                logger.warning(f"PaddleOCR 提交失败 (第{attempt}次): {last_error}")
        except requests.exceptions.Timeout:
            last_error = "请求超时"
            logger.warning(f"PaddleOCR 提交超时 (第{attempt}次)")
        except requests.exceptions.ConnectionError as e:
            last_error = f"连接错误: {e}"
            logger.warning(f"PaddleOCR 连接错误 (第{attempt}次): {e}")

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_DELAY * attempt)

    if not job_id:
        raise RuntimeError(f"PaddleOCR 提交 job 失败（已重试{MAX_RETRIES}次）: {last_error}")

    # 2) 轮询 job 状态直至完成（带整体超时）
    logger.info(f"PaddleOCR job 已提交 jobId={job_id}，开始轮询")
    jsonl_url = ""
    deadline = time.time() + JOB_TIMEOUT
    while time.time() < deadline:
        rr = requests.get(f"{api_url}/{job_id}", headers=headers, timeout=30)
        if rr.status_code != 200:
            raise RuntimeError(f"PaddleOCR 查询 job 状态失败: HTTP {rr.status_code}: {rr.text[:200]}")
        jd = rr.json()["data"]
        state = jd.get("state")
        if state in ("pending", "running"):
            time.sleep(POLL_INTERVAL)
            continue
        if state == "done":
            jsonl_url = jd["resultUrl"]["jsonUrl"]
            break
        if state == "failed":
            raise RuntimeError(f"PaddleOCR job 处理失败: {jd.get('errorMsg', '未知原因')}")
        raise RuntimeError(f"PaddleOCR job 返回未知状态: {state}")
    else:
        raise RuntimeError(f"PaddleOCR job 轮询超时（{JOB_TIMEOUT}s）未完成 jobId={job_id}")

    # 3) 下载 jsonl 结果并提取 Markdown
    jl = requests.get(jsonl_url, timeout=60)
    jl.raise_for_status()
    markdown = _extract_markdown_from_jsonl(jl.text)
    if not markdown:
        raise RuntimeError("PaddleOCR job 结果为空，未提取到 Markdown 文本")
    return markdown
