"""系统配置管理 — 从 .env 文件读取环境变量"""

import logging
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载项目根目录的 .env 文件
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)


class Settings:
    # QQ邮箱IMAP
    IMAP_HOST: str = os.getenv("IMAP_HOST", "imap.qq.com")
    IMAP_PORT: int = int(os.getenv("IMAP_PORT", "993"))
    IMAP_USER: str = os.getenv("IMAP_USER", "")
    IMAP_PASSWORD: str = os.getenv("IMAP_PASSWORD", "")
    # 前端提示用户投递简历的邮箱，默认同 IMAP_USER
    RESUME_INBOX: str = os.getenv("RESUME_INBOX", "") or IMAP_USER

    # 邮件拉取间隔（分钟）
    EMAIL_FETCH_INTERVAL: int = int(os.getenv("EMAIL_FETCH_INTERVAL", "10"))

    # 邮件拉取回溯天数（按日期范围拉取最近 N 天的邮件，配合去重避免重复处理）
    EMAIL_FETCH_LOOKBACK_DAYS: int = int(os.getenv("EMAIL_FETCH_LOOKBACK_DAYS", "30"))

    # PaddleOCR
    PADDLE_OCR_API_URL: str = os.getenv("PADDLE_OCR_API_URL", "")
    PADDLE_OCR_TOKEN: str = os.getenv("PADDLE_OCR_TOKEN", "")
    PADDLE_OCR_MODEL: str = os.getenv("PADDLE_OCR_MODEL", "PaddleOCR-VL-1.6")

    # LLM 大模型配置（OpenAI兼容协议，支持智谱/DeepSeek/通义千问/Moonshot/Ollama等）
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "") or os.getenv("ZHIPU_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "glm-4-flash")
    # 主模型不可用（网关断供/限流/超时）时依次尝试的备用模型，逗号分隔
    LLM_MODEL_FALLBACKS: list[str] = [
        m.strip() for m in os.getenv("LLM_MODEL_FALLBACKS", "").split(",") if m.strip()
    ]
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.1"))
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "2000"))
    LLM_TOP_P: float | None = float(os.getenv("LLM_TOP_P")) if os.getenv("LLM_TOP_P") else None

    # 学历权重配置（第一学历权重，其余学历合计权重为 1 - 此值）
    SCHOOL_WEIGHT_UNDERGRAD: float = float(os.getenv("SCHOOL_WEIGHT_UNDERGRAD", "0.7"))

    # 综合分数权重：能力得分占比（岗位匹配度占比 = 1 - 此值）
    SCORE_WEIGHT_ABILITY: float = float(os.getenv("SCORE_WEIGHT_ABILITY", "0.7"))

    # 岗位匹配度5维度权重
    JOB_MATCH_WEIGHT_SKILL: float = float(os.getenv("JOB_MATCH_WEIGHT_SKILL", "0.25"))
    JOB_MATCH_WEIGHT_EXPERIENCE: float = float(os.getenv("JOB_MATCH_WEIGHT_EXPERIENCE", "0.25"))
    JOB_MATCH_WEIGHT_DOMAIN: float = float(os.getenv("JOB_MATCH_WEIGHT_DOMAIN", "0.15"))
    JOB_MATCH_WEIGHT_DEPTH: float = float(os.getenv("JOB_MATCH_WEIGHT_DEPTH", "0.25"))
    JOB_MATCH_WEIGHT_POTENTIAL: float = float(os.getenv("JOB_MATCH_WEIGHT_POTENTIAL", "0.10"))

    # 优先级阈值
    PRIORITY_THRESHOLD_SUPER_HIGH: int = int(os.getenv("PRIORITY_THRESHOLD_SUPER_HIGH", "85"))
    PRIORITY_THRESHOLD_HIGH: int = int(os.getenv("PRIORITY_THRESHOLD_HIGH", "70"))
    PRIORITY_THRESHOLD_MEDIUM: int = int(os.getenv("PRIORITY_THRESHOLD_MEDIUM", "50"))

    # JWT
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

    # 存储路径
    RESUME_STORAGE_PATH: str = os.getenv(
        "RESUME_STORAGE_PATH",
        str(Path(__file__).resolve().parent.parent / "resumes"),
    )
    DATABASE_PATH: str = os.getenv(
        "DATABASE_PATH",
        str(Path(__file__).resolve().parent.parent / "data" / "resume_ai.db"),
    )

    # 默认管理员
    DEFAULT_ADMIN_USERNAME: str = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")
    DEFAULT_ADMIN_DISPLAY_NAME: str = os.getenv("DEFAULT_ADMIN_DISPLAY_NAME", "管理员")


settings = Settings()

# 启动时校验 JWT_SECRET_KEY
if not settings.JWT_SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET_KEY 未配置！请在 .env 文件中设置 JWT_SECRET_KEY（至少 32 个字符的随机字符串）"
    )
if len(settings.JWT_SECRET_KEY) < 16:
    logging.getLogger("config").warning(
        "JWT_SECRET_KEY 过短（%d字符），建议至少 32 字符", len(settings.JWT_SECRET_KEY)
    )
if settings.DEFAULT_ADMIN_PASSWORD == "admin123":
    logging.getLogger("config").warning(
        "⚠ 默认管理员密码未修改！请在 .env 中设置 DEFAULT_ADMIN_PASSWORD 为安全密码"
    )
