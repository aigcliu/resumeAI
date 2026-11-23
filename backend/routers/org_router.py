"""组织架构管理 API：团队、方向、成员、组织树"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from database import get_db
from models import User, Team, Direction, OrgMembership, Position, Candidate
from dependencies import (
    get_current_user, require_admin,
    check_org_permission, recalculate_user_role,
)

router = APIRouter(prefix="/api/org", tags=["组织管理"])


# ─── Pydantic Schemas ───


class TeamCreate(BaseModel):
    name: str
    description: str = ""
    manager_user_id: int | None = None


class TeamUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class ManagerAssign(BaseModel):
    user_id: int | None = None  # None 表示取消经理


class DirectionCreate(BaseModel):
    name: str
    description: str = ""


class DirectionUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class MemberAdd(BaseModel):
    user_id: int
    role: str = "member"  # lead / member


class MemberRoleUpdate(BaseModel):
    role: str  # lead / member


class MemberTransfer(BaseModel):
    to_org_type: str   # teams / directions
    to_org_id: int
    role: str = "member"  # lead / member


# ─── 团队管理（仅 admin） ───


@router.post("/teams")
def create_team(
    req: TeamCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    existing = db.query(Team).filter(Team.name == req.name.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="团队名称已存在")
    team = Team(
        name=req.name.strip(),
        description=req.description,
        created_by=admin.id,
    )
    if req.manager_user_id:
        mgr = db.query(User).filter(User.id == req.manager_user_id).first()
        if not mgr:
            raise HTTPException(status_code=404, detail="指定的经理用户不存在")
        team.manager_user_id = mgr.id
    db.add(team)
    db.commit()
    db.refresh(team)

    # 指定经理后自动变更角色
    if team.manager_user_id:
        mgr = db.query(User).filter(User.id == team.manager_user_id).first()
        if mgr and mgr.role != "admin":
            mgr.role = "manager"
            db.commit()

    return _team_summary(team, db)


@router.get("/teams")
def list_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """团队列表（按权限过滤）"""
    query = db.query(Team).filter(Team.status == "active").options(joinedload(Team.manager))
    if current_user.role == "manager":
        query = query.filter(Team.manager_user_id == current_user.id)
    elif current_user.role != "admin":
        # leader/member 只能看到自己所在的团队
        my_team_ids = _user_team_ids(current_user, db)
        query = query.filter(Team.id.in_(my_team_ids)) if my_team_ids else query.filter(False)
    teams = query.order_by(Team.created_at.desc()).all()
    return [_team_summary(t, db) for t in teams]


@router.get("/teams/{team_id}")
def get_team(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在")
    return _team_detail(team, db)


@router.put("/teams/{team_id}")
def update_team(
    team_id: int,
    req: TeamUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在")
    if req.name is not None:
        dup = db.query(Team).filter(Team.name == req.name.strip(), Team.id != team_id).first()
        if dup:
            raise HTTPException(status_code=400, detail="团队名称已存在")
        team.name = req.name.strip()
    if req.description is not None:
        team.description = req.description
    db.commit()
    db.refresh(team)
    return _team_summary(team, db)


@router.delete("/teams/{team_id}")
def archive_team(
    team_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在")
    team.status = "archived"
    db.commit()
    return {"message": f"团队「{team.name}」已归档"}


@router.put("/teams/{team_id}/manager")
def assign_manager(
    team_id: int,
    req: ManagerAssign,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在")

    old_manager_id = team.manager_user_id

    if req.user_id is None:
        # 取消经理
        team.manager_user_id = None
        db.commit()
        if old_manager_id:
            old_mgr = db.query(User).filter(User.id == old_manager_id).first()
            if old_mgr:
                recalculate_user_role(old_mgr, db)
        return {"message": "已取消团队经理"}

    mgr = db.query(User).filter(User.id == req.user_id).first()
    if not mgr:
        raise HTTPException(status_code=404, detail="用户不存在")

    team.manager_user_id = mgr.id
    if mgr.role != "admin":
        mgr.role = "manager"
    db.commit()

    # 旧经理角色降级检查
    if old_manager_id and old_manager_id != req.user_id:
        old_mgr = db.query(User).filter(User.id == old_manager_id).first()
        if old_mgr:
            recalculate_user_role(old_mgr, db)

    return {"message": f"已指定「{mgr.display_name}」为团队经理"}


# ─── 子方向管理（admin + 本团队 manager） ───


@router.post("/teams/{team_id}/directions")
def create_direction(
    team_id: int,
    req: DirectionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    team = db.query(Team).filter(Team.id == team_id, Team.status == "active").first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在或已归档")
    # 创建方向权限：admin 或本团队 manager
    if current_user.role != "admin":
        if current_user.role != "manager" or team.manager_user_id != current_user.id:
            raise HTTPException(status_code=403, detail="仅管理员或本团队经理可创建方向")

    existing = db.query(Direction).filter(
        Direction.name == req.name.strip(), Direction.team_id == team_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该团队下已存在同名方向")

    direction = Direction(
        name=req.name.strip(),
        description=req.description,
        team_id=team_id,
        created_by=current_user.id,
    )
    db.add(direction)
    db.commit()
    db.refresh(direction)
    return _direction_summary(direction, db)


@router.get("/teams/{team_id}/directions")
def list_directions(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="团队不存在")
    directions = (
        db.query(Direction)
        .filter(Direction.team_id == team_id, Direction.status == "active")
        .order_by(Direction.created_at.desc())
        .all()
    )
    return [_direction_summary(d, db) for d in directions]


@router.get("/directions/{direction_id}")
def get_direction(
    direction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    direction = db.query(Direction).filter(Direction.id == direction_id).first()
    if not direction:
        raise HTTPException(status_code=404, detail="方向不存在")
    return _direction_detail(direction, db)


@router.put("/directions/{direction_id}")
def update_direction(
    direction_id: int,
    req: DirectionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    direction = db.query(Direction).filter(Direction.id == direction_id).first()
    if not direction:
        raise HTTPException(status_code=404, detail="方向不存在")
    # 权限：admin 或该方向所属团队的 manager
    check_org_permission(current_user, "directions", direction_id, db, action="manage")

    if req.name is not None:
        dup = db.query(Direction).filter(
            Direction.name == req.name.strip(),
            Direction.team_id == direction.team_id,
            Direction.id != direction_id,
        ).first()
        if dup:
            raise HTTPException(status_code=400, detail="该团队下已存在同名方向")
        direction.name = req.name.strip()
    if req.description is not None:
        direction.description = req.description
    db.commit()
    db.refresh(direction)
    return _direction_summary(direction, db)


@router.delete("/directions/{direction_id}")
def archive_direction(
    direction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    direction = db.query(Direction).filter(Direction.id == direction_id).first()
    if not direction:
        raise HTTPException(status_code=404, detail="方向不存在")
    check_org_permission(current_user, "directions", direction_id, db, action="manage")
    direction.status = "archived"
    db.commit()
    return {"message": f"方向「{direction.name}」已归档"}


# ─── 组织成员管理 ───


@router.post("/{org_type}/{org_id}/members")
def add_member(
    org_type: str,
    org_id: int,
    req: MemberAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的组织类型，应为 teams 或 directions")
    if req.role not in ("lead", "member"):
        raise HTTPException(status_code=400, detail="角色应为 lead 或 member")

    # 添加 lead 需要更高权限
    action = "manage" if req.role == "lead" else "member_manage"
    check_org_permission(current_user, org_type, org_id, db, action=action)

    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 检查组织是否存在
    _org_type_val = "team" if org_type == "teams" else "direction"
    if org_type == "teams":
        org = db.query(Team).filter(Team.id == org_id, Team.status == "active").first()
    else:
        org = db.query(Direction).filter(Direction.id == org_id, Direction.status == "active").first()
    if not org:
        raise HTTPException(status_code=404, detail="组织不存在或已归档")

    # 防止重复
    existing = db.query(OrgMembership).filter(
        OrgMembership.user_id == req.user_id,
        OrgMembership.org_type == _org_type_val,
        OrgMembership.org_id == org_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该用户已在此组织中")

    membership = OrgMembership(
        user_id=req.user_id,
        org_type=_org_type_val,
        org_id=org_id,
        role=req.role,
        created_by=current_user.id,
    )
    db.add(membership)
    db.flush()

    # 被添加为方向负责人时，自动变更角色为 leader
    if _org_type_val == "direction" and req.role == "lead":
        if user.role not in ("admin", "manager"):
            user.role = "leader"
            db.flush()

    db.commit()
    return {"message": f"已将「{user.display_name}」添加到组织"}


@router.get("/{org_type}/{org_id}/members")
def list_members(
    org_type: str,
    org_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的组织类型")

    _org_type_val = "team" if org_type == "teams" else "direction"
    members = (
        db.query(OrgMembership)
        .options(joinedload(OrgMembership.user))
        .filter(
            OrgMembership.org_type == _org_type_val,
            OrgMembership.org_id == org_id,
        )
        .order_by(OrgMembership.created_at.desc())
        .all()
    )
    result = []
    for m in members:
        result.append({
            "user_id": m.user_id,
            "display_name": m.user.display_name if m.user else "",
            "username": m.user.username if m.user else "",
            "role": m.role,
            "user_role": m.user.role if m.user else "",
            "created_at": m.created_at.isoformat() if m.created_at else "",
        })
    return result


@router.put("/{org_type}/{org_id}/members/{user_id}")
def update_member_role(
    org_type: str,
    org_id: int,
    user_id: int,
    req: MemberRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的组织类型")
    if req.role not in ("lead", "member"):
        raise HTTPException(status_code=400, detail="角色应为 lead 或 member")

    check_org_permission(current_user, org_type, org_id, db, action="manage")

    _org_type_val = "team" if org_type == "teams" else "direction"
    membership = db.query(OrgMembership).filter(
        OrgMembership.user_id == user_id,
        OrgMembership.org_type == _org_type_val,
        OrgMembership.org_id == org_id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="该用户不在此组织中")

    old_role = membership.role
    membership.role = req.role
    db.flush()

    user = db.query(User).filter(User.id == user_id).first()
    if user:
        # 升级为 lead 时自动变更角色
        if _org_type_val == "direction" and req.role == "lead":
            if user.role not in ("admin", "manager"):
                user.role = "leader"
                db.flush()
        # 从 lead 降级为 member 时，检查是否需要降级角色
        elif _org_type_val == "direction" and old_role == "lead" and req.role == "member":
            recalculate_user_role(user, db)

    db.commit()
    return {"message": "成员角色已更新"}


@router.delete("/{org_type}/{org_id}/members/{user_id}")
def remove_member(
    org_type: str,
    org_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的组织类型")

    check_org_permission(current_user, org_type, org_id, db, action="member_manage")

    _org_type_val = "team" if org_type == "teams" else "direction"
    membership = db.query(OrgMembership).filter(
        OrgMembership.user_id == user_id,
        OrgMembership.org_type == _org_type_val,
        OrgMembership.org_id == org_id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="该用户不在此组织中")

    was_lead = membership.role == "lead"
    db.delete(membership)
    db.flush()

    # 移除方向负责人后检查角色降级
    if _org_type_val == "direction" and was_lead:
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            recalculate_user_role(user, db)

    db.commit()
    return {"message": "已将成员移出组织"}


@router.post("/{org_type}/{org_id}/members/{user_id}/transfer")
def transfer_member(
    org_type: str,
    org_id: int,
    user_id: int,
    req: MemberTransfer,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """将成员从一个组织转移到另一个组织"""
    if org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的源组织类型")
    if req.to_org_type not in ("teams", "directions"):
        raise HTTPException(status_code=400, detail="无效的目标组织类型")
    if req.role not in ("lead", "member"):
        raise HTTPException(status_code=400, detail="角色应为 lead 或 member")

    # 检查源组织和目标组织的权限
    check_org_permission(current_user, org_type, org_id, db, action="member_manage")
    check_org_permission(current_user, req.to_org_type, req.to_org_id, db, action="member_manage")

    _from_type = "team" if org_type == "teams" else "direction"
    _to_type = "team" if req.to_org_type == "teams" else "direction"

    # 检查源成员关系存在
    membership = db.query(OrgMembership).filter(
        OrgMembership.user_id == user_id,
        OrgMembership.org_type == _from_type,
        OrgMembership.org_id == org_id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="该用户不在源组织中")

    # 检查目标组织存在
    if _to_type == "team":
        target = db.query(Team).filter(Team.id == req.to_org_id, Team.status == "active").first()
    else:
        target = db.query(Direction).filter(Direction.id == req.to_org_id, Direction.status == "active").first()
    if not target:
        raise HTTPException(status_code=404, detail="目标组织不存在或已归档")

    # 检查目标不重复
    existing = db.query(OrgMembership).filter(
        OrgMembership.user_id == user_id,
        OrgMembership.org_type == _to_type,
        OrgMembership.org_id == req.to_org_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该用户已在目标组织中")

    # 记录旧状态
    was_lead = membership.role == "lead"

    # 删除源关系
    db.delete(membership)
    db.flush()

    # 创建目标关系
    new_membership = OrgMembership(
        user_id=user_id,
        org_type=_to_type,
        org_id=req.to_org_id,
        role=req.role,
        created_by=current_user.id,
    )
    db.add(new_membership)
    db.flush()

    # 角色重算
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        if _to_type == "direction" and req.role == "lead":
            if user.role not in ("admin", "manager"):
                user.role = "leader"
                db.flush()
        elif _from_type == "direction" and was_lead:
            recalculate_user_role(user, db)

    db.commit()

    target_name = target.name if hasattr(target, "name") else str(req.to_org_id)
    return {"message": f"已将成员转移到「{target_name}」"}


# ─── 组织树查询 ───


@router.get("/tree")
def org_tree(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取完整组织树（按权限裁剪），含各节点岗位数统计"""
    teams_query = db.query(Team).filter(Team.status == "active").options(joinedload(Team.manager))

    if current_user.role == "manager":
        teams_query = teams_query.filter(Team.manager_user_id == current_user.id)
    elif current_user.role != "admin":
        my_team_ids = _user_team_ids(current_user, db)
        if my_team_ids:
            teams_query = teams_query.filter(Team.id.in_(my_team_ids))
        else:
            return []

    teams = teams_query.order_by(Team.name).all()

    # 批量查询所有方向
    team_ids = [t.id for t in teams]
    all_directions = (
        db.query(Direction)
        .filter(Direction.team_id.in_(team_ids), Direction.status == "active")
        .order_by(Direction.name)
        .all()
    ) if team_ids else []

    dir_by_team: dict[int, list] = {}
    for d in all_directions:
        dir_by_team.setdefault(d.team_id, []).append(d)

    # 批量查询方向的全部成员
    dir_ids = [d.id for d in all_directions]
    all_memberships = (
        db.query(OrgMembership)
        .options(joinedload(OrgMembership.user))
        .filter(
            OrgMembership.org_type == "direction",
            OrgMembership.org_id.in_(dir_ids),
        )
        .all()
    ) if dir_ids else []

    leads_by_dir: dict[int, list] = {}
    members_by_dir: dict[int, list] = {}
    for m in all_memberships:
        info = {
            "id": m.user_id,
            "display_name": m.user.display_name if m.user else "",
            "role": m.role,
        }
        members_by_dir.setdefault(m.org_id, []).append(info)
        if m.role == "lead":
            leads_by_dir.setdefault(m.org_id, []).append(info)

    # 批量查询岗位数
    pos_count_by_team = {}
    pos_count_by_dir = {}
    if team_ids:
        team_counts = (
            db.query(Position.team_id, func.count(Position.id))
            .filter(Position.team_id.in_(team_ids), Position.status == "active")
            .group_by(Position.team_id)
            .all()
        )
        pos_count_by_team = dict(team_counts)
    if dir_ids:
        dir_counts = (
            db.query(Position.direction_id, func.count(Position.id))
            .filter(Position.direction_id.in_(dir_ids), Position.status == "active")
            .group_by(Position.direction_id)
            .all()
        )
        pos_count_by_dir = dict(dir_counts)

    # 成员数直接从 members_by_dir 计算
    member_count_by_dir = {k: len(v) for k, v in members_by_dir.items()}

    # 批量查询团队级别成员
    members_by_team: dict[int, list] = {}
    if team_ids:
        team_memberships = (
            db.query(OrgMembership)
            .options(joinedload(OrgMembership.user))
            .filter(
                OrgMembership.org_type == "team",
                OrgMembership.org_id.in_(team_ids),
            )
            .all()
        )
        for m in team_memberships:
            members_by_team.setdefault(m.org_id, []).append({
                "id": m.user_id,
                "display_name": m.user.display_name if m.user else "",
                "role": m.role,
            })

    result = []
    for t in teams:
        directions_data = []
        for d in dir_by_team.get(t.id, []):
            directions_data.append({
                "id": d.id,
                "name": d.name,
                "description": d.description or "",
                "leads": leads_by_dir.get(d.id, []),
                "members": members_by_dir.get(d.id, []),
                "position_count": pos_count_by_dir.get(d.id, 0),
                "member_count": member_count_by_dir.get(d.id, 0),
            })
        result.append({
            "id": t.id,
            "name": t.name,
            "description": t.description or "",
            "manager": {
                "id": t.manager.id,
                "display_name": t.manager.display_name,
            } if t.manager else None,
            "position_count": pos_count_by_team.get(t.id, 0),
            "members": members_by_team.get(t.id, []),
            "directions": directions_data,
        })
    return result


@router.get("/my-scope")
def my_scope(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的管辖范围摘要"""
    from dependencies import get_user_scope
    scope = get_user_scope(current_user, db)
    return {
        "role": current_user.role,
        "is_global": scope.is_global,
        "team_ids": scope.team_ids,
        "direction_ids": scope.direction_ids,
        "position_ids": scope.position_ids,
        "readonly_position_ids": scope.readonly_position_ids,
    }


# ─── 辅助函数 ───


def _user_team_ids(user: User, db: Session) -> list[int]:
    """获取用户所在的团队 ID 列表"""
    # 通过方向成员关系查找
    dir_memberships = db.query(OrgMembership.org_id).filter(
        OrgMembership.user_id == user.id,
        OrgMembership.org_type == "direction",
    ).all()
    dir_ids = [m[0] for m in dir_memberships]
    team_ids = set()
    if dir_ids:
        dirs = db.query(Direction.team_id).filter(Direction.id.in_(dir_ids)).all()
        team_ids.update(d[0] for d in dirs)
    # 通过团队成员关系查找
    team_memberships = db.query(OrgMembership.org_id).filter(
        OrgMembership.user_id == user.id,
        OrgMembership.org_type == "team",
    ).all()
    team_ids.update(m[0] for m in team_memberships)
    return list(team_ids)


def _team_summary(team: Team, db: Session) -> dict:
    direction_count = db.query(func.count(Direction.id)).filter(
        Direction.team_id == team.id, Direction.status == "active"
    ).scalar()
    position_count = db.query(func.count(Position.id)).filter(
        Position.team_id == team.id, Position.status == "active"
    ).scalar()
    member_count = db.query(func.count(OrgMembership.id)).filter(
        OrgMembership.org_type == "team",
        OrgMembership.org_id == team.id,
    ).scalar()
    manager_info = None
    if team.manager_user_id:
        mgr = team.manager if hasattr(team, 'manager') and team.manager else db.query(User).filter(User.id == team.manager_user_id).first()
        if mgr:
            manager_info = {"id": mgr.id, "display_name": mgr.display_name}
    return {
        "id": team.id,
        "name": team.name,
        "description": team.description or "",
        "status": team.status,
        "manager": manager_info,
        "direction_count": direction_count,
        "position_count": position_count,
        "member_count": member_count,
        "created_at": team.created_at.isoformat() if team.created_at else "",
    }


def _team_detail(team: Team, db: Session) -> dict:
    base = _team_summary(team, db)
    directions = (
        db.query(Direction)
        .filter(Direction.team_id == team.id, Direction.status == "active")
        .order_by(Direction.name)
        .all()
    )
    base["directions"] = [_direction_summary(d, db) for d in directions]
    return base


def _direction_summary(direction: Direction, db: Session) -> dict:
    position_count = db.query(func.count(Position.id)).filter(
        Position.direction_id == direction.id, Position.status == "active"
    ).scalar()
    leads = (
        db.query(OrgMembership)
        .options(joinedload(OrgMembership.user))
        .filter(
            OrgMembership.org_type == "direction",
            OrgMembership.org_id == direction.id,
            OrgMembership.role == "lead",
        )
        .all()
    )
    member_count = db.query(func.count(OrgMembership.id)).filter(
        OrgMembership.org_type == "direction",
        OrgMembership.org_id == direction.id,
    ).scalar()
    return {
        "id": direction.id,
        "name": direction.name,
        "description": direction.description or "",
        "team_id": direction.team_id,
        "status": direction.status,
        "leads": [
            {"id": m.user_id, "display_name": m.user.display_name if m.user else ""}
            for m in leads
        ],
        "position_count": position_count,
        "member_count": member_count,
        "created_at": direction.created_at.isoformat() if direction.created_at else "",
    }


def _direction_detail(direction: Direction, db: Session) -> dict:
    base = _direction_summary(direction, db)
    # 添加岗位列表
    positions = (
        db.query(Position)
        .filter(Position.direction_id == direction.id, Position.status == "active")
        .order_by(Position.created_at.desc())
        .all()
    )
    base["positions"] = [
        {"id": p.id, "title": p.title, "status": p.status}
        for p in positions
    ]
    return base
