"""认证相关 API：登录、获取当前用户、创建用户、用户列表"""

import time
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from database import get_db
from models import User, Position, PositionGrant
from auth import verify_password, hash_password, create_access_token
from dependencies import get_current_user, require_admin

# 登录频率限制：每个用户名 5 分钟内最多 5 次失败尝试
_LOGIN_WINDOW = 300  # 5 分钟
_LOGIN_MAX_ATTEMPTS = 5
_login_attempts: dict[str, list[float]] = defaultdict(list)


def _check_login_rate(username: str):
    """检查登录频率，超限则抛 429"""
    now = time.time()
    attempts = _login_attempts[username]
    # 清理过期记录
    _login_attempts[username] = [t for t in attempts if now - t < _LOGIN_WINDOW]
    if len(_login_attempts[username]) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="登录尝试过于频繁，请5分钟后重试")


def _record_login_failure(username: str):
    _login_attempts[username].append(time.time())


def _clear_login_attempts(username: str):
    _login_attempts.pop(username, None)


def _auto_grant_all_positions(user_id: int, db: Session, granted_by: int = 1):
    """将所有岗位自动授权给指定用户（跳过已有授权的）"""
    positions = db.query(Position).all()
    for p in positions:
        exists = db.query(PositionGrant).filter(
            PositionGrant.position_id == p.id,
            PositionGrant.user_id == user_id,
        ).first()
        if not exists:
            db.add(PositionGrant(position_id=p.id, user_id=user_id, granted_by=granted_by))
    db.commit()

router = APIRouter(prefix="/api/auth", tags=["认证"])


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    display_name: str
    created_at: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str
    display_name: str = ""


class UpdateUserRequest(BaseModel):
    display_name: str | None = None
    role: str | None = None
    password: str | None = None


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    _check_login_rate(req.username)
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        _record_login_failure(req.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    _clear_login_attempts(req.username)
    token = create_access_token({"user_id": user.id, "role": user.role})
    return LoginResponse(
        access_token=token,
        user=UserOut(id=user.id, username=user.username, role=user.role,
                     display_name=user.display_name, created_at=user.created_at.isoformat()),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut(id=current_user.id, username=current_user.username, role=current_user.role,
                   display_name=current_user.display_name, created_at=current_user.created_at.isoformat())


@router.put("/change-password")
def change_password(req: ChangePasswordRequest, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if not verify_password(req.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码至少6位")
    current_user.password_hash = hash_password(req.new_password)
    db.commit()
    return {"message": "密码修改成功"}


@router.post("/users", response_model=UserOut)
def create_user(req: CreateUserRequest, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if req.role not in ("admin", "leader", "member", "hr"):
        raise HTTPException(status_code=400, detail="角色必须为 admin、leader、member 或 hr")
    existing = db.query(User).filter(User.username == req.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")
    user = User(username=req.username, password_hash=hash_password(req.password),
                role=req.role, display_name=req.display_name or req.username)
    db.add(user)
    db.commit()
    db.refresh(user)
    # HR 用户创建时自动授权所有岗位
    if user.role == "hr":
        _auto_grant_all_positions(user.id, db, granted_by=_admin.id)
    return UserOut(id=user.id, username=user.username, role=user.role,
                   display_name=user.display_name, created_at=user.created_at.isoformat())


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 管理员和Leader可以查询用户列表（Leader需要用于岗位授权选人）
    if current_user.role not in ("admin", "leader"):
        raise HTTPException(status_code=403, detail="权限不足")
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserOut(id=u.id, username=u.username, role=u.role,
                    display_name=u.display_name, created_at=u.created_at.isoformat()) for u in users]


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, req: UpdateUserRequest, db: Session = Depends(get_db),
                admin: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if req.display_name is not None:
        user.display_name = req.display_name
    if req.role is not None:
        if req.role not in ("admin", "leader", "member", "hr"):
            raise HTTPException(status_code=400, detail="角色必须为 admin、leader、member 或 hr")
        old_role = user.role
        user.role = req.role
        # 角色变更为 HR 时自动授权所有岗位
        if req.role == "hr" and old_role != "hr":
            _auto_grant_all_positions(user.id, db, granted_by=admin.id)
    if req.password is not None:
        if len(req.password) < 4:
            raise HTTPException(status_code=400, detail="密码至少4位")
        user.password_hash = hash_password(req.password)
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, username=user.username, role=user.role,
                   display_name=user.display_name, created_at=user.created_at.isoformat())


@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db),
                admin: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="不能删除自己的账号")
    # 清除该用户的岗位授权
    from models import PositionGrant
    db.query(PositionGrant).filter(PositionGrant.user_id == user_id).delete()
    db.delete(user)
    db.commit()
    return {"message": f"用户「{user.display_name}」已删除"}
