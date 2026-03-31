"""数据库初始化脚本 — 建表 + 创建默认管理员账号"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from database import engine, Base, SessionLocal
from models import User
from auth import hash_password
from config import settings


def init_database():
    """创建所有表"""
    Base.metadata.create_all(bind=engine)
    print("数据库表创建完成")


def create_default_admin():
    """创建默认管理员账号（如不存在）"""
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USERNAME).first()
        if existing:
            print(f"管理员账号 '{settings.DEFAULT_ADMIN_USERNAME}' 已存在，跳过创建")
            return

        admin = User(
            username=settings.DEFAULT_ADMIN_USERNAME,
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            role="admin",
            display_name=settings.DEFAULT_ADMIN_DISPLAY_NAME,
        )
        db.add(admin)
        db.commit()
        print(f"默认管理员账号创建成功: {settings.DEFAULT_ADMIN_USERNAME} / {settings.DEFAULT_ADMIN_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
    create_default_admin()
    print("数据库初始化完成！")
