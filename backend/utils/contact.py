"""简历正文联系方式解析工具 — 用于候选人查重"""

import re

# 中国大陆手机号：1开头，第二位3-9，共11位
_PHONE_PATTERN = re.compile(r'(?<!\d)1[3-9]\d{9}(?!\d)')
_EMAIL_PATTERN = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def extract_phone_from_text(text: str) -> str:
    """从简历文本中提取第一个手机号"""
    if not text:
        return ""
    m = _PHONE_PATTERN.search(text)
    return m.group(0) if m else ""


def extract_email_from_text(text: str) -> str:
    """从简历文本中提取第一个邮箱"""
    if not text:
        return ""
    m = _EMAIL_PATTERN.search(text)
    return m.group(0).lower() if m else ""
