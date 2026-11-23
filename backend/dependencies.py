"""FastAPI 依赖注入 — 认证与权限校验"""

from dataclasses import dataclass, field
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from database import get_db
from auth import decode_access_token
from models import User, PositionGrant, Position, Team, Direction, OrgMembership, HRPermission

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


def require_hr(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """要求当前用户拥有 HR 权限（admin/manager 自动具备，leader/member 需手动授予）"""
    if not has_hr_permission(db, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无 HR 权限")
    return current_user


def get_user_hr_team_ids(db: Session, user: User) -> list[int] | None:
    """返回用户拥有 HR 权限的团队 ID 列表。admin 返回 None 表示全部。"""
    if user.role == "admin":
        return None
    if user.role == "manager":
        return [t.id for t in db.query(Team).filter(
            Team.manager_user_id == user.id, Team.status == "active"
        ).all()]
    # leader / member：通过 HRPermission 表
    perms = db.query(HRPermission.team_id).filter(HRPermission.user_id == user.id).all()
    return [p[0] for p in perms]


def has_hr_permission(db: Session, user: User) -> bool:
    """判断用户是否拥有任意团队的 HR 权限"""
    if user.role in ("admin", "manager"):
        return True
    return db.query(HRPermission).filter(HRPermission.user_id == user.id).first() is not None


def get_hr_positions(db: Session, user: User) -> list[int] | None:
    """获取用户有 HR 权限操作的岗位 ID 列表，admin 返回 None 表示全部"""
    team_ids = get_user_hr_team_ids(db, user)
    if team_ids is None:
        return None  # admin 全部
    if not team_ids:
        return []
    pids = [p[0] for p in db.query(Position.id).filter(Position.team_id.in_(team_ids)).all()]
    return pids


# ─── v2.0 权限判定核心函数 ───


@dataclass
class UserScope:
    """用户管辖范围"""
    is_global: bool = False          # admin
    team_ids: list[int] = field(default_factory=list)
    direction_ids: list[int] = field(default_factory=list)
    position_ids: list[int] = field(default_factory=list)  # 具体可操作的岗位
    readonly_position_ids: list[int] = field(default_factory=list)  # member 只读


def get_user_scope(user: User, db: Session) -> UserScope:
    """返回当前用户的管辖范围（基于权限继承）"""
    if user.role == "admin":
        return UserScope(is_global=True)

    scope = UserScope()

    if user.role == "manager":
        teams = db.query(Team).filter(Team.manager_user_id == user.id, Team.status == "active").all()
        scope.team_ids = [t.id for t in teams]
        pids = set()
        if scope.team_ids:
            positions = db.query(Position.id).filter(Position.team_id.in_(scope.team_ids)).all()
            pids.update(p[0] for p in positions)
        scope.position_ids = list(pids)
        # 被单独授权的岗位（不在本团队的）为只读
        granted = db.query(PositionGrant.position_id).filter(
            PositionGrant.user_id == user.id
        ).all()
        granted_pids = set(g[0] for g in granted) - pids
        scope.readonly_position_ids = list(granted_pids)
        return scope

    if user.role == "leader":
        # 作为方向负责人的岗位
        lead_memberships = db.query(OrgMembership).filter(
            OrgMembership.user_id == user.id,
            OrgMembership.org_type == "direction",
            OrgMembership.role == "lead",
        ).all()
        scope.direction_ids = [m.org_id for m in lead_memberships]
        pids = set()
        if scope.direction_ids:
            dir_positions = db.query(Position.id).filter(
                Position.direction_id.in_(scope.direction_ids)
            ).all()
            pids.update(p[0] for p in dir_positions)
        # 自己创建的岗位
        created = db.query(Position.id).filter(Position.created_by == user.id).all()
        pids.update(p[0] for p in created)
        # 被授权的岗位
        granted = db.query(PositionGrant.position_id).filter(
            PositionGrant.user_id == user.id
        ).all()
        pids.update(g[0] for g in granted)
        scope.position_ids = list(pids)
        return scope

    if user.role == "member":
        granted = db.query(PositionGrant.position_id).filter(
            PositionGrant.user_id == user.id
        ).all()
        scope.readonly_position_ids = [g[0] for g in granted]
        return scope

    return scope


def check_position_permission(user: User, position: Position, db: Session, action: str = "view"):
    """
    检查用户对某个岗位是否有指定操作权限。
    遵循层级继承原则：admin ⊃ manager ⊃ leader ⊃ member
    action: "view" / "edit" / "grant"
    """
    if not position:
        raise HTTPException(status_code=404, detail="岗位不存在")

    # 1. admin 全局通过
    if user.role == "admin":
        return

    # 2. manager 本团队通过（继承所有下级权限）+ 被单独授权的岗位（仅查看）
    if user.role == "manager":
        team = db.query(Team).filter(
            Team.manager_user_id == user.id,
            Team.id == position.team_id,
        ).first()
        if team:
            return
        # 被单独授权的岗位仅允许查看
        grant = db.query(PositionGrant).filter(
            PositionGrant.position_id == position.id,
            PositionGrant.user_id == user.id,
        ).first()
        if grant:
            if action == "view":
                return
            raise HTTPException(status_code=403, detail="被授权岗位仅可查看，不可编辑")
        raise HTTPException(status_code=403, detail="该岗位不在您管理的团队范围内")

    # 3. HR 权限：拥有该岗位所属团队的 HR 权限即可查看
    if action == "view" and position.team_id:
        hr_team_ids = get_user_hr_team_ids(db, user)
        if hr_team_ids is not None and position.team_id in hr_team_ids:
            return

    # 4. leader 方向负责人
    if user.role == "leader":
        if position.direction_id:
            is_lead = db.query(OrgMembership).filter(
                OrgMembership.user_id == user.id,
                OrgMembership.org_type == "direction",
                OrgMembership.org_id == position.direction_id,
                OrgMembership.role == "lead",
            ).first()
            if is_lead:
                return
        # 自己创建的岗位
        if position.created_by == user.id:
            return
        # 被授权的岗位：可查看 + 可再授权给本方向成员，但不可编辑/关闭
        grant = db.query(PositionGrant).filter(
            PositionGrant.position_id == position.id,
            PositionGrant.user_id == user.id,
        ).first()
        if grant:
            if action in ("view", "grant"):
                return
            raise HTTPException(status_code=403, detail="被授权岗位仅可查看和转授权，不可编辑或关闭")
        raise HTTPException(status_code=403, detail="无权操作此岗位")

    # 5. member 仅 view（查看/筛选/导入），不能 grant/create
    if user.role == "member":
        if action in ("grant", "create"):
            raise HTTPException(status_code=403, detail="该角色无权执行此操作")
        grant = db.query(PositionGrant).filter(
            PositionGrant.position_id == position.id,
            PositionGrant.user_id == user.id,
        ).first()
        if grant:
            return
        raise HTTPException(status_code=403, detail="无权访问此岗位")

    raise HTTPException(status_code=403, detail="权限不足")


def check_org_permission(user: User, org_type: str, org_id: int, db: Session, action: str = "manage"):
    """
    检查用户对某个组织节点是否有管理权限。
    action: "manage" / "member_manage"
    """
    if user.role == "admin":
        return

    if org_type == "teams":
        # 团队管理权限：仅 admin（已在上面返回）
        if action == "member_manage":
            team = db.query(Team).filter(Team.id == org_id, Team.manager_user_id == user.id).first()
            if team:
                return
        raise HTTPException(status_code=403, detail="仅管理员可管理团队")

    if org_type == "directions":
        direction = db.query(Direction).filter(Direction.id == org_id).first()
        if not direction:
            raise HTTPException(status_code=404, detail="方向不存在")
        # manager 可管理本团队下的方向
        if user.role == "manager":
            team = db.query(Team).filter(
                Team.id == direction.team_id,
                Team.manager_user_id == user.id,
            ).first()
            if team:
                return
        # leader 仅可管理本方向成员
        if user.role == "leader" and action == "member_manage":
            is_lead = db.query(OrgMembership).filter(
                OrgMembership.user_id == user.id,
                OrgMembership.org_type == "direction",
                OrgMembership.org_id == org_id,
                OrgMembership.role == "lead",
            ).first()
            if is_lead:
                return
        raise HTTPException(status_code=403, detail="无权管理此组织")

    raise HTTPException(status_code=400, detail="无效的组织类型")


def recalculate_user_role(user: User, db: Session):
    """
    撤销管理职位后，检查用户是否仍担任任何管理职位，否则降级为 member。
    仅处理 manager/leader 角色的降级，admin 不受影响。
    """
    if user.role not in ("manager", "leader"):
        return

    # 检查是否仍是某个团队的经理
    is_manager = db.query(Team).filter(Team.manager_user_id == user.id).first()
    if is_manager:
        if user.role != "manager":
            user.role = "manager"
            db.flush()
        return

    # 检查是否仍是某个方向的负责人
    is_lead = db.query(OrgMembership).filter(
        OrgMembership.user_id == user.id,
        OrgMembership.org_type == "direction",
        OrgMembership.role == "lead",
    ).first()
    if is_lead:
        if user.role != "leader":
            user.role = "leader"
            db.flush()
        return

    # 不再担任任何管理职位，降级为 member
    user.role = "member"
    db.flush()
