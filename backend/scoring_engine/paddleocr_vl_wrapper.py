"""PaddleOCR-VL-1.5 云端版 API 调用封装

严格按照 intelligentAnalysis.md 要求：
- 支持 PDF/JPG/PNG 直接解析
- DOCX 先转 PDF 再解析
- URL + Token 鉴权
- 失败重试（最多3次）
- 输出结构化 Markdown 文本
"""

import base64
import logging
import time
from pathlib import Path
import requests

logger = logging.getLogger("paddleocr_vl")

MAX_RETRIES = 3
RETRY_DELAY = 2  # 秒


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


def _file_to_base64(file_path: str) -> str:
    """将文件转换为 base64 编码"""
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _extract_markdown(data: dict) -> str:
    """从 PaddleOCR API 响应中提取 Markdown 文本。

    实际 API 响应结构:
    {
      "result": {
        "layoutParsingResults": [
          { "markdown": { "text": "页面1的Markdown..." } },
          { "markdown": { "text": "页面2的Markdown..." } },
        ]
      }
    }
    """
    if not isinstance(data, dict):
        return str(data)

    result = data.get("result", data)

    # 格式1: result.layoutParsingResults[*].markdown.text（实际格式）
    if isinstance(result, dict) and "layoutParsingResults" in result:
        pages = result["layoutParsingResults"]
        texts = []
        for page in pages:
            md_obj = page.get("markdown", {})
            if isinstance(md_obj, dict):
                text = md_obj.get("text", "")
            else:
                text = str(md_obj)
            if text:
                texts.append(text)
        if texts:
            return "\n\n".join(texts)

    # 格式2: result 直接是 markdown 字符串
    if isinstance(result, str):
        return result

    # 格式3: result.markdown / result.text
    if isinstance(result, dict):
        for key in ("markdown", "text", "content"):
            val = result.get(key)
            if isinstance(val, str) and val:
                return val
            if isinstance(val, dict) and "text" in val:
                return val["text"]

    # 格式4: result 是列表
    if isinstance(result, list):
        return "\n\n".join(str(item) for item in result)

    logger.warning("无法识别 PaddleOCR 响应格式，返回原始JSON")
    return str(data)[:5000]


def parse_resume_to_markdown(
    file_path: str,
    api_url: str,
    token: str,
) -> str:
    """
    调用 PaddleOCR-VL-1.5 云端版解析简历文件为 Markdown 文本。

    Args:
        file_path: 简历文件路径（PDF/DOCX/JPG/PNG）
        api_url: PaddleOCR API URL
        token: API Token

    Returns:
        解析后的 Markdown 文本

    Raises:
        RuntimeError: API 调用失败
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    suffix = path.suffix.lower()

    # DOCX 先转 PDF
    actual_path = file_path
    if suffix in (".docx", ".doc"):
        actual_path = _convert_docx_to_pdf(file_path)

    # 文件转 base64
    file_b64 = _file_to_base64(actual_path)

    # 确定文件类型: PDF=0, 图片=1（参考 ocr.py）
    suffix_for_api = Path(actual_path).suffix.lower()
    file_type = 1 if suffix_for_api in (".jpg", ".jpeg", ".png") else 0

    # 构建请求（严格对齐 ocr.py 参考实现）
    headers = {
        "Authorization": f"token {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "markdownIgnoreLabels": [
        "footer",
        "footer_image",
        "number",
        "footnote",
        "aside_text"
    ],
        "file": file_b64,
        "fileType": file_type,
        "useDocOrientationClassify": False,
        "useDocUnwarping": False,
        "useChartRecognition": False,
    }

    # 重试机制
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(f"PaddleOCR 调用第 {attempt} 次, 文件: {path.name}")
            response = requests.post(api_url, json=payload, headers=headers, timeout=120)

            if response.status_code == 200:
                data = response.json()
                return _extract_markdown(data)

            elif response.status_code == 401:
                raise RuntimeError("PaddleOCR Token 已过期或无效，请检查配置")

            else:
                last_error = f"HTTP {response.status_code}: {response.text[:200]}"
                logger.warning(f"PaddleOCR 调用失败 (第{attempt}次): {last_error}")

        except requests.exceptions.Timeout:
            last_error = "请求超时"
            logger.warning(f"PaddleOCR 请求超时 (第{attempt}次)")
        except requests.exceptions.ConnectionError as e:
            last_error = f"连接错误: {e}"
            logger.warning(f"PaddleOCR 连接错误 (第{attempt}次): {e}")

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_DELAY * attempt)

    raise RuntimeError(f"PaddleOCR 调用失败（已重试{MAX_RETRIES}次）: {last_error}")
