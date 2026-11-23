"""HR 权限管理 API：列表、授予、撤销"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from database import get_db
from models import User, Team, HRPermission, OrgMembership
from dependencies import get_current_user

router = APIRouter(prefix="/api/hr-permissions", tags=["HR权限管理"])

HR_TEAM_NAME = "HR招聘组"


def _get_hr_team(db: Session) -> Team | None:
    return db.query(Team).filter(Team.name == HR_TEAM_NAME, Team.status == "active").first()


def _get_hr_team_member_ids(db: Session, hr_team: Team) -> set[int]:
    """返回 HR招聘组 所有成员 user_id（含团队级 + 方向级 + manager）"""
    member_ids: set[int] = set()
    if hr_team.manager_user_id:
        member_ids.add(hr_team.manager_user_id)
    for om in db.query(OrgMembership).filter(
        OrgMembership.org_type == "team", OrgMembership.org_id == hr_team.id
    ).all():
        member_ids.add(om.user_id)
    # 方向级成员也算 HR 招聘组成员
    from models import Direction
    dir_ids = [d.id for d in db.query(Direction).filter(Direction.team_id == hr_team.id).all()]
    if dir_ids:
        for om in db.query(OrgMembership).filter(
            OrgMembership.org_type == "direction", OrgMembership.org_id.in_(dir_ids)
        ).all():
            member_ids.add(om.user_id)
    return member_ids


def _get_team_member_ids(db: Session, team: Team) -> set[int]:
    """返回团队所有成员 user_id（含团队级 + 方向级 + manager）"""
    member_ids: set[int] = set()
    if team.manager_user_id:
        member_ids.add(team.manager_user_id)
    for om in db.query(OrgMembership).filter(
        OrgMembership.org_type == "team", OrgMembership.org_id == team.id
    ).all():
        member_ids.add(om.user_id)
    from models import Direction
    dir_ids = [d.id for d in db.query(Direction).filter(Direction.team_id == team.id).all()]
    if dir_ids:
        for om in db.query(OrgMembership).filter(
            OrgMembership.org_type == "direction", OrgMembership.org_id.in_(dir_ids)
        ).all():
            member_ids.add(om.user_id)
    return member_ids


class HRPermissionOut(BaseModel):
    id: int
    user_id: int
    username: str
    display_name: str
    user_role: str
    team_id: int
    team_name: str
    granted_by_name: str
    created_at: str


class HRPermissionCreate(BaseModel):
    user_id: int
    team_id: int


class GrantOptionUser(BaseModel):
    id: int
    username: str
    display_name: str
    role: str


class GrantOptionTeam(BaseModel):
    id: int
    name: str


class GrantOptions(BaseModel):
    users: list[GrantOptionUser]
    teams: list[GrantOptionTeam]


@router.get("/grant-options", response_model=GrantOptions)
def get_grant_options(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """返回当前用户可授权的用户列表和团队列表"""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可管理 HR 权限")

    hr_team = _get_hr_team(db)

    if current_user.role == "admin":
        # admin: 所有 leader/member 用户，所有活跃团队
        users = db.query(User).filter(User.role.in_(("leader", "member"))).all()
        teams = db.query(Team).filter(Team.status == "active").all()
    else:
        # manager
        managed_teams = db.query(Team).filter(
            Team.manager_user_id == current_user.id, Team.status == "active"
        ).all()
        is_hr_manager = hr_team and any(t.id == hr_team.id for t in managed_teams)

        if is_hr_manager:
            # HR招聘组 manager: 可授权任意团队，但用户限 HR招聘组 内成员
            teams = db.query(Team).filter(Team.status == "active").all()
            hr_member_ids = _get_hr_team_member_ids(db, hr_team)
            users = db.query(User).filter(
                User.id.in_(hr_member_ids),
                User.role.in_(("leader", "member")),
            ).all()
        else:
            # 普通 manager: 只能授权自己管理的团队，用户限本团队成员 + HR招聘组成员
            teams = managed_teams
            allowed_user_ids: set[int] = set()
            for t in managed_teams:
                allowed_user_ids |= _get_team_member_ids(db, t)
            if hr_team:
                allowed_user_ids |= _get_hr_team_member_ids(db, hr_team)
            users = db.query(User).filter(
                User.id.in_(allowed_user_ids),
                User.role.in_(("leader", "member")),
            ).all()

    return GrantOptions(
        users=[GrantOptionUser(id=u.id, username=u.username, display_name=u.display_name, role=u.role) for u in users],
        teams=[GrantOptionTeam(id=t.id, name=t.name) for t in teams],
    )


@router.get("", response_model=list[HRPermissionOut])
def list_hr_permissions(
    team_id: int | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出 HR 权限（admin 全部，manager 本团队）"""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可管理 HR 权限")

    query = db.query(HRPermission)
    if current_user.role == "manager":
        managed_team_ids = [t.id for t in db.query(Team).filter(
            Team.manager_user_id == current_user.id, Team.status == "active"
        ).all()]
        if not managed_team_ids:
            return []
        query = query.filter(HRPermission.team_id.in_(managed_team_ids))

    if team_id:
        query = query.filter(HRPermission.team_id == team_id)

    perms = query.options(
        joinedload(HRPermission.user),
        joinedload(HRPermission.team),
        joinedload(HRPermission.granter),
    ).all()
    result = []
    for p in perms:
        result.append(HRPermissionOut(
            id=p.id,
            user_id=p.user_id,
            username=p.user.username,
            display_name=p.user.display_name,
            user_role=p.user.role,
            team_id=p.team_id,
            team_name=p.team.name,
            granted_by_name=p.granter.display_name if p.granter else "",
            created_at=p.created_at.isoformat(),
        ))
    return result


@router.post("", response_model=HRPermissionOut)
def grant_hr_permission(
    req: HRPermissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """授予 HR 权限（user_id + team_id）"""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可授予 HR 权限")

    # 验证团队
    team = db.query(Team).filter(Team.id == req.team_id, Team.status == "active").first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在或已归档")

    # 验证目标用户
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role in ("admin", "manager"):
        raise HTTPException(status_code=400, detail="admin 和 manager 自动具备 HR 权限，无需手动授予")

    # 权限校验
    if current_user.role == "manager":
        hr_team = _get_hr_team(db)
        managed_teams = db.query(Team).filter(
            Team.manager_user_id == current_user.id, Team.status == "active"
        ).all()
        managed_team_ids = {t.id for t in managed_teams}
        is_hr_manager = hr_team and hr_team.id in managed_team_ids

        if is_hr_manager:
            # HR招聘组 manager: 可授权任意团队，但用户必须是 HR招聘组 成员
            hr_member_ids = _get_hr_team_member_ids(db, hr_team)
            if user.id not in hr_member_ids:
                raise HTTPException(status_code=403, detail="HR招聘组经理只能为 HR招聘组内成员授予权限")
        else:
            # 普通 manager: 只能授权本团队
            if req.team_id not in managed_team_ids:
                raise HTTPException(status_code=403, detail="只能为本团队授予 HR 权限")
            # 用户必须是本团队成员或 HR招聘组成员
            allowed_user_ids: set[int] = set()
            for t in managed_teams:
                allowed_user_ids |= _get_team_member_ids(db, t)
            if hr_team:
                allowed_user_ids |= _get_hr_team_member_ids(db, hr_team)
            if user.id not in allowed_user_ids:
                raise HTTPException(status_code=403, detail="只能为本团队成员或 HR招聘组成员授予权限")

    # 检查重复
    existing = db.query(HRPermission).filter(
        HRPermission.user_id == req.user_id,
        HRPermission.team_id == req.team_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该用户已拥有此团队的 HR 权限")

    perm = HRPermission(
        user_id=req.user_id,
        team_id=req.team_id,
        granted_by=current_user.id,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)

    return HRPermissionOut(
        id=perm.id,
        user_id=perm.user_id,
        username=user.username,
        display_name=user.display_name,
        user_role=user.role,
        team_id=perm.team_id,
        team_name=team.name,
        granted_by_name=current_user.display_name,
        created_at=perm.created_at.isoformat(),
    )


@router.delete("/{perm_id}")
def revoke_hr_permission(
    perm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """撤销 HR 权限"""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="仅管理员和团队经理可撤销 HR 权限")

    perm = db.query(HRPermission).filter(HRPermission.id == perm_id).first()
    if not perm:
        raise HTTPException(status_code=404, detail="权限记录不存在")

    # manager 只能撤销本团队的
    if current_user.role == "manager":
        team = db.query(Team).filter(
            Team.id == perm.team_id, Team.manager_user_id == current_user.id
        ).first()
        if not team:
            raise HTTPException(status_code=403, detail="只能撤销本团队的 HR 权限")

    db.delete(perm)
    db.commit()
    return {"message": "HR 权限已撤销"}
