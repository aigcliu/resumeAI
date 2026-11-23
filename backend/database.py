"""SQLAlchemy 数据库引擎与 Session 管理"""

from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from config import settings

# 确保数据库目录存在
db_path = Path(settings.DATABASE_PATH)
db_path.parent.mkdir(parents=True, exist_ok=True)

SQLALCHEMY_DATABASE_URL = f"sqlite:///{settings.DATABASE_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


# 一次性设置 WAL 模式（在 engine 创建后立即执行，而非每次连接）
import sqlite3 as _sqlite3
_tmp_conn = _sqlite3.connect(settings.DATABASE_PATH)
_tmp_conn.execute("PRAGMA journal_mode=WAL")
_tmp_conn.close()
del _tmp_conn


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):
    """每次连接时设置 SQLite 性能 PRAGMA（不含 journal_mode）"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA cache_size=-64000")  # 64MB
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI 依赖：获取数据库 Session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
