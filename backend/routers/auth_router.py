"""认证相关 API：登录、获取当前用户、创建用户、用户列表"""

import time
import threading
from cachetools import TTLCache
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from database import get_db
from models import User, Position, PositionGrant, Team, Direction, OrgMembership, HRPermission
from auth import verify_password, hash_password, create_access_token
from dependencies import get_current_user, require_admin, has_hr_permission, get_user_hr_team_ids

# 登录频率限制：每个用户名 5 分钟内最多 5 次失败尝试
_LOGIN_WINDOW = 300  # 5 分钟
_LOGIN_MAX_ATTEMPTS = 5
_login_attempts: TTLCache = TTLCache(maxsize=10000, ttl=_LOGIN_WINDOW)
_login_lock = threading.Lock()


def _check_login_rate(username: str):
    """检查登录频率，超限则抛 429"""
    with _login_lock:
        attempts = _login_attempts.get(username, [])
        if len(attempts) >= _LOGIN_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="登录尝试过于频繁，请5分钟后重试")


def _record_login_failure(username: str):
    with _login_lock:
        attempts = _login_attempts.get(username, [])
        attempts.append(time.time())
        _login_attempts[username] = attempts


def _clear_login_attempts(username: str):
    with _login_lock:
        _login_attempts.pop(username, None)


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
    org_info: str = ""  # 组织归属描述
    has_hr_permission: bool = False
    hr_team_ids: list[int] = []


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str = "member"
    display_name: str = ""
    direction_id: int | None = None  # 创建 leader 时必填，指定归属方向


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
    org_info = _build_user_org_info([user.id], db).get(user.id, "")
    hr_perm = has_hr_permission(db, user)
    hr_teams = get_user_hr_team_ids(db, user) or []
    return LoginResponse(
        access_token=token,
        user=UserOut(id=user.id, username=user.username, role=user.role,
                     display_name=user.display_name, created_at=user.created_at.isoformat(),
                     org_info=org_info, has_hr_permission=hr_perm, hr_team_ids=hr_teams),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_info = _build_user_org_info([current_user.id], db).get(current_user.id, "")
    hr_perm = has_hr_permission(db, current_user)
    hr_teams = get_user_hr_team_ids(db, current_user) or []
    return UserOut(id=current_user.id, username=current_user.username, role=current_user.role,
                   display_name=current_user.display_name, created_at=current_user.created_at.isoformat(),
                   org_info=org_info, has_hr_permission=hr_perm, hr_team_ids=hr_teams)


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
def create_user(req: CreateUserRequest, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """创建用户（admin/manager/leader 可创建，权限各异）"""
    ALL_ROLES = ("admin", "manager", "leader", "member")
    if req.role not in ALL_ROLES:
        raise HTTPException(status_code=400, detail=f"角色必须为 {', '.join(ALL_ROLES)} 之一")

    # 创建者权限校验
    if current_user.role == "admin":
        if req.role not in ("manager", "leader", "member"):
            raise HTTPException(status_code=400, detail="管理员可创建 manager/leader/member 角色用户")
    elif current_user.role == "manager":
        if req.role not in ("leader", "member"):
            raise HTTPException(status_code=400, detail="团队经理仅可创建 leader 和 member 角色用户")
    elif current_user.role == "leader":
        if req.role != "member":
            raise HTTPException(status_code=400, detail="方向负责人仅可创建 member 角色用户")
    else:
        raise HTTPException(status_code=403, detail="当前角色无权创建用户")

    # 创建 leader 时必须指定归属方向
    if req.role == "leader" and not req.direction_id:
        raise HTTPException(status_code=400, detail="创建 leader 时必须指定归属方向 (direction_id)")

    # 验证 direction_id 有效性及创建者权限
    if req.direction_id:
        direction = db.query(Direction).filter(
            Direction.id == req.direction_id, Direction.status == "active"
        ).first()
        if not direction:
            raise HTTPException(status_code=404, detail="指定的方向不存在或已归档")
        # manager 只能选本团队下的方向
        if current_user.role == "manager":
            team = db.query(Team).filter(
                Team.id == direction.team_id,
                Team.manager_user_id == current_user.id,
            ).first()
            if not team:
                raise HTTPException(status_code=403, detail="只能选择本团队下的方向")
        # leader 只能选本方向
        if current_user.role == "leader":
            is_lead = db.query(OrgMembership).filter(
                OrgMembership.user_id == current_user.id,
                OrgMembership.org_type == "direction",
                OrgMembership.org_id == req.direction_id,
                OrgMembership.role == "lead",
            ).first()
            if not is_lead:
                raise HTTPException(status_code=403, detail="只能选择您负责的方向")

    existing = db.query(User).filter(User.username == req.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")

    user = User(username=req.username, password_hash=hash_password(req.password),
                role=req.role, display_name=req.display_name or req.username)
    db.add(user)
    db.commit()
    db.refresh(user)

    # 创建 leader 时自动加入方向（role=lead）
    if req.role == "leader" and req.direction_id:
        membership = OrgMembership(
            user_id=user.id,
            org_type="direction",
            org_id=req.direction_id,
            role="lead",
            created_by=current_user.id,
        )
        db.add(membership)
        db.commit()

    # 创建 member 时自动加入创建者的组织
    if req.role == "member":
        if current_user.role == "manager":
            # manager 创建的 member 加入本团队
            teams = db.query(Team).filter(Team.manager_user_id == current_user.id, Team.status == "active").all()
            for t in teams[:1]:  # 加入第一个管理的团队
                exists = db.query(OrgMembership).filter(
                    OrgMembership.user_id == user.id,
                    OrgMembership.org_type == "team",
                    OrgMembership.org_id == t.id,
                ).first()
                if not exists:
                    db.add(OrgMembership(
                        user_id=user.id, org_type="team", org_id=t.id,
                        role="member", created_by=current_user.id,
                    ))
            db.commit()
        elif current_user.role == "leader":
            # leader 创建的 member 加入本方向
            lead_dirs = db.query(OrgMembership).filter(
                OrgMembership.user_id == current_user.id,
                OrgMembership.org_type == "direction",
                OrgMembership.role == "lead",
            ).all()
            for ld in lead_dirs[:1]:  # 加入第一个负责的方向
                exists = db.query(OrgMembership).filter(
                    OrgMembership.user_id == user.id,
                    OrgMembership.org_type == "direction",
                    OrgMembership.org_id == ld.org_id,
                ).first()
                if not exists:
                    db.add(OrgMembership(
                        user_id=user.id, org_type="direction", org_id=ld.org_id,
                        role="member", created_by=current_user.id,
                    ))
            db.commit()
        elif req.direction_id:
            # admin 创建并指定方向的 member
            exists = db.query(OrgMembership).filter(
                OrgMembership.user_id == user.id,
                OrgMembership.org_type == "direction",
                OrgMembership.org_id == req.direction_id,
            ).first()
            if not exists:
                db.add(OrgMembership(
                    user_id=user.id, org_type="direction", org_id=req.direction_id,
                    role="member", created_by=current_user.id,
                ))
                db.commit()

    return UserOut(id=user.id, username=user.username, role=user.role,
                   display_name=user.display_name, created_at=user.created_at.isoformat())


def _build_user_org_info(user_ids: list[int], db: Session) -> dict[int, str]:
    """批量构建用户的组织归属描述"""
    if not user_ids:
        return {}

    # manager: 通过 Team.manager_user_id 查
    managed_teams = db.query(Team).filter(
        Team.manager_user_id.in_(user_ids), Team.status == "active"
    ).all()
    manager_team_map: dict[int, list[str]] = {}
    for t in managed_teams:
        manager_team_map.setdefault(t.manager_user_id, []).append(t.name)

    # leader/member: 通过 OrgMembership 查
    memberships = (
        db.query(OrgMembership)
        .filter(OrgMembership.user_id.in_(user_ids))
        .all()
    )

    # 批量加载团队和方向名称
    team_ids_needed = set()
    dir_ids_needed = set()
    for m in memberships:
        if m.org_type == "team":
            team_ids_needed.add(m.org_id)
        elif m.org_type == "direction":
            dir_ids_needed.add(m.org_id)

    team_name_map = {}
    if team_ids_needed:
        for t in db.query(Team).filter(Team.id.in_(team_ids_needed)).all():
            team_name_map[t.id] = t.name

    dir_info_map = {}  # dir_id -> (dir_name, team_name)
    if dir_ids_needed:
        dirs = db.query(Direction).filter(Direction.id.in_(dir_ids_needed)).all()
        parent_team_ids = set(d.team_id for d in dirs if d.team_id)
        parent_teams = {}
        if parent_team_ids:
            for t in db.query(Team).filter(Team.id.in_(parent_team_ids)).all():
                parent_teams[t.id] = t.name
        for d in dirs:
            dir_info_map[d.id] = (d.name, parent_teams.get(d.team_id, ""))

    # 构建每个用户的组织描述
    user_orgs: dict[int, list[str]] = {}
    for m in memberships:
        if m.org_type == "team":
            name = team_name_map.get(m.org_id, "")
            if name:
                user_orgs.setdefault(m.user_id, []).append(name)
        elif m.org_type == "direction":
            info = dir_info_map.get(m.org_id)
            if info:
                dir_name, team_name = info
                label = f"{team_name}/{dir_name}" if team_name else dir_name
                user_orgs.setdefault(m.user_id, []).append(label)

    # manager 用团队经理关系
    result: dict[int, str] = {}
    for uid in user_ids:
        parts = []
        if uid in manager_team_map:
            parts.extend(manager_team_map[uid])
        if uid in user_orgs:
            for o in user_orgs[uid]:
                if o not in parts:
                    parts.append(o)
        result[uid] = "、".join(parts)
    return result


@router.get("/users", response_model=list[UserOut])
def list_users(
    include_managers: bool = Query(False, description="是否额外包含所有 manager（跨团队流转用）"),
    for_grant: bool = Query(False, description="岗位授权场景，leader 返回同团队用户"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """用户列表（admin/manager/leader 可查询，按权限范围过滤）"""
    if current_user.role not in ("admin", "manager", "leader"):
        raise HTTPException(status_code=403, detail="权限不足")

    if current_user.role == "admin":
        users = db.query(User).order_by(User.created_at.desc()).all()
    elif current_user.role == "manager":
        # 返回本团队成员
        team_ids = [t.id for t in db.query(Team).filter(Team.manager_user_id == current_user.id).all()]
        if team_ids:
            # 团队成员（通过 org_memberships）
            team_member_ids = [m[0] for m in db.query(OrgMembership.user_id).filter(
                OrgMembership.org_type == "team", OrgMembership.org_id.in_(team_ids)
            ).all()]
            # 团队下方向的成员
            dir_ids = [d.id for d in db.query(Direction).filter(Direction.team_id.in_(team_ids)).all()]
            dir_member_ids = []
            if dir_ids:
                dir_member_ids = [m[0] for m in db.query(OrgMembership.user_id).filter(
                    OrgMembership.org_type == "direction", OrgMembership.org_id.in_(dir_ids)
                ).all()]
            all_ids = list(set(team_member_ids + dir_member_ids + [current_user.id]))
            # 跨团队流转时额外包含所有 manager
            if include_managers:
                manager_ids = [u.id for u in db.query(User).filter(User.role == "manager").all()]
                all_ids = list(set(all_ids + manager_ids))
            users = db.query(User).filter(User.id.in_(all_ids)).order_by(User.created_at.desc()).all()
        else:
            users = [current_user]
    else:
        # leader
        lead_dirs = db.query(OrgMembership.org_id).filter(
            OrgMembership.user_id == current_user.id,
            OrgMembership.org_type == "direction",
            OrgMembership.role == "lead",
        ).all()
        dir_ids = [d[0] for d in lead_dirs]
        all_ids = {current_user.id}
        if dir_ids:
            # 本方向的所有成员（含 leader 和 member）
            member_ids = [m[0] for m in db.query(OrgMembership.user_id).filter(
                OrgMembership.org_type == "direction", OrgMembership.org_id.in_(dir_ids)
            ).all()]
            all_ids.update(member_ids)
            # 岗位授权场景：扩展到同团队所有用户
            if for_grant:
                team_ids = [t.team_id for t in db.query(Direction.team_id).filter(Direction.id.in_(dir_ids)).all()]
                if team_ids:
                    team_member_ids = [m[0] for m in db.query(OrgMembership.user_id).filter(
                        OrgMembership.org_type == "team", OrgMembership.org_id.in_(team_ids)
                    ).all()]
                    all_ids.update(team_member_ids)
                    all_dir_ids = [d.id for d in db.query(Direction).filter(Direction.team_id.in_(team_ids)).all()]
                    if all_dir_ids:
                        all_dir_member_ids = [m[0] for m in db.query(OrgMembership.user_id).filter(
                            OrgMembership.org_type == "direction", OrgMembership.org_id.in_(all_dir_ids)
                        ).all()]
                        all_ids.update(all_dir_member_ids)
        users = db.query(User).filter(User.id.in_(list(all_ids))).order_by(User.created_at.desc()).all() if all_ids else [current_user]

    # 批量查询组织归属信息
    user_ids = [u.id for u in users]
    org_info_map = _build_user_org_info(user_ids, db)

    return [UserOut(id=u.id, username=u.username, role=u.role,
                    display_name=u.display_name, created_at=u.created_at.isoformat(),
                    org_info=org_info_map.get(u.id, "")) for u in users]


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, req: UpdateUserRequest, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """编辑用户（admin/manager/leader 可编辑其权限范围内的用户）"""
    if current_user.role not in ("admin", "manager", "leader"):
        raise HTTPException(status_code=403, detail="无权编辑用户")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 权限校验：不能编辑同级或更高角色
    ROLE_LEVEL = {"admin": 4, "manager": 3, "leader": 2, "member": 1}
    if ROLE_LEVEL.get(user.role, 0) >= ROLE_LEVEL.get(current_user.role, 0):
        raise HTTPException(status_code=403, detail="无权编辑该用户")

    if req.display_name is not None:
        user.display_name = req.display_name
    if req.role is not None:
        if current_user.role != "admin":
            raise HTTPException(status_code=403, detail="仅管理员可修改用户角色")
        if req.role not in ("admin", "manager", "leader", "member"):
            raise HTTPException(status_code=400, detail="角色必须为 admin、manager、leader 或 member")
        user.role = req.role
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
                current_user: User = Depends(get_current_user)):
    """删除用户（admin/manager/leader 可删除其权限范围内的用户）"""
    if current_user.role not in ("admin", "manager", "leader"):
        raise HTTPException(status_code=403, detail="无权删除用户")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="不能删除自己的账号")

    # 权限校验：不能删除同级或更高角色
    ROLE_LEVEL = {"admin": 4, "manager": 3, "leader": 2, "member": 1}
    if ROLE_LEVEL.get(user.role, 0) >= ROLE_LEVEL.get(current_user.role, 0):
        raise HTTPException(status_code=403, detail="无权删除该用户")

    # 清除该用户的岗位授权、组织成员关系和 HR 权限
    from models import PositionGrant
    db.query(PositionGrant).filter(PositionGrant.user_id == user_id).delete()
    db.query(OrgMembership).filter(OrgMembership.user_id == user_id).delete()
    db.query(HRPermission).filter(HRPermission.user_id == user_id).delete()
    # 清除该用户作为团队经理的记录
    db.query(Team).filter(Team.manager_user_id == user_id).update({"manager_user_id": None})
    db.delete(user)
    db.commit()
    return {"message": f"用户「{user.display_name}」已删除"}
