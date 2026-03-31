"""FastAPI 依赖注入 — 认证与权限校验"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from database import get_db
from auth import decode_access_token
from models import User, PositionGrant, Position

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """解析 JWT Token，返回当前登录用户"""
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭据")
    try:
        user_id = int(payload.get("user_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭据")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """要求当前用户为管理员"""
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="权限不足，需要管理员权限")
    return current_user


def require_hr(current_user: User = Depends(get_current_user)) -> User:
    """要求当前用户为 HR 或管理员"""
    if current_user.role not in ("admin", "hr"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅 HR 和管理员可访问")
    return current_user


def get_hr_positions(db: Session, user: User) -> list[int] | None:
    """获取 HR 有权限的岗位 ID 列表，admin 返回 None 表示全部（不过滤）"""
    if user.role == "admin":
        return None
    granted = db.query(PositionGrant.position_id).filter(
        PositionGrant.user_id == user.id
    ).all()
    return [g[0] for g in granted]
