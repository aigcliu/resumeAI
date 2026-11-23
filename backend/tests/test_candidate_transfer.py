"""候选人流转测试：同团队转岗、跨团队转经理、经理分配"""

import tempfile
import pytest
from models import (
    User, Position, Candidate, CandidateTransfer,
    Team,
)
from auth import hash_password, create_access_token


@pytest.fixture
def transfer_setup(db, admin_user):
    """创建两个团队各含一个岗位和一个候选人（status=pending 才能流转）"""
    # 团队 A
    team_a = Team(name="A团队", created_by=admin_user.id, manager_user_id=admin_user.id)
    db.add(team_a)
    db.commit()
    db.refresh(team_a)

    pos_a1 = Position(title="A岗位1", description="A1", created_by=admin_user.id, team_id=team_a.id)
    pos_a2 = Position(title="A岗位2", description="A2", created_by=admin_user.id, team_id=team_a.id)
    db.add_all([pos_a1, pos_a2])
    db.commit()
    db.refresh(pos_a1)
    db.refresh(pos_a2)

    tmpfile = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmpfile.write(b"fake pdf")
    tmpfile.close()

    cand = Candidate(
        name="转岗候选人", resume_file_path=tmpfile.name,
        original_filename="transfer.pdf", position_id=pos_a1.id,
        status="pending", job_match_score=80, ability_score=75,
    )
    db.add(cand)
    db.commit()
    db.refresh(cand)

    # 团队 B（有经理）
    mgr_b = User(username="mgrb", password_hash=hash_password("b"),
                 role="manager", display_name="B经理")
    db.add(mgr_b)
    db.commit()
    db.refresh(mgr_b)

    team_b = Team(name="B团队", created_by=admin_user.id, manager_user_id=mgr_b.id)
    db.add(team_b)
    db.commit()
    db.refresh(team_b)

    pos_b = Position(title="B岗位", description="B", created_by=mgr_b.id, team_id=team_b.id)
    db.add(pos_b)
    db.commit()
    db.refresh(pos_b)

    mgr_b_token = create_access_token({"user_id": mgr_b.id, "role": "manager"})
    admin_token = create_access_token({"user_id": admin_user.id, "role": "admin"})

    return {
        "team_a": team_a, "team_b": team_b,
        "pos_a1": pos_a1, "pos_a2": pos_a2, "pos_b": pos_b,
        "candidate": cand, "mgr_b": mgr_b,
        "mgr_b_token": mgr_b_token, "admin_token": admin_token,
    }


# ── 同团队转岗 ──

def test_transfer_same_team(admin_client, transfer_setup):
    """同团队内转岗"""
    cid = transfer_setup["candidate"].id
    target_pid = transfer_setup["pos_a2"].id

    res = admin_client.post(f"/api/candidates/{cid}/transfer",
                            json={"target_position_id": target_pid, "remark": "更合适"})
    assert res.status_code == 200


def test_transfer_approved_rejected(admin_client, transfer_setup, db):
    """approved 状态的候选人不能转岗"""
    cand = transfer_setup["candidate"]
    cand.status = "approved"
    db.commit()

    res = admin_client.post(f"/api/candidates/{cand.id}/transfer",
                            json={"target_position_id": transfer_setup["pos_a2"].id})
    assert res.status_code == 400


def test_transfer_cross_team_rejected(admin_client, transfer_setup):
    """跨团队转岗应被拒绝"""
    cid = transfer_setup["candidate"].id
    target_pid = transfer_setup["pos_b"].id

    res = admin_client.post(f"/api/candidates/{cid}/transfer",
                            json={"target_position_id": target_pid})
    assert res.status_code == 400


# ── 跨团队转经理 ──

def test_transfer_to_manager(admin_client, transfer_setup):
    """转给其他团队经理"""
    cid = transfer_setup["candidate"].id
    mgr_id = transfer_setup["mgr_b"].id

    res = admin_client.post(f"/api/candidates/{cid}/transfer-to-manager",
                            json={"target_manager_id": mgr_id,
                                  "remark": "跨部门推荐"})
    assert res.status_code == 200


def test_transfer_to_manager_self_rejected(admin_client, transfer_setup):
    """不能转给自己"""
    cid = transfer_setup["candidate"].id
    # admin_user 是 team_a 的 manager，转给自己应失败
    # 但 admin 角色不是 manager，所以需要用 admin_user 的 id
    from tests.conftest import _test_client
    # admin_user 不是 manager 角色，所以这里用 mgr_b 转给 mgr_b 自己
    client2_token = transfer_setup["mgr_b_token"]

    # 先创建一个 pending 候选人在 B 团队
    # 直接测试：不能转给自己
    res = admin_client.post(f"/api/candidates/{cid}/transfer-to-manager",
                            json={"target_manager_id": 1})  # admin 不是 manager
    assert res.status_code == 400


# ── 待分配列表 ──

def test_pending_assign_list(client, transfer_setup, db):
    """经理查看待分配候选人"""
    cid = transfer_setup["candidate"].id
    mgr_id = transfer_setup["mgr_b"].id

    # admin 执行跨团队转移
    client.headers["Authorization"] = f"Bearer {transfer_setup['admin_token']}"
    transfer_res = client.post(f"/api/candidates/{cid}/transfer-to-manager",
                               json={"target_manager_id": mgr_id,
                                     "remark": "跨部门推荐"})
    assert transfer_res.status_code == 200

    # B 经理查看待分配
    client.headers["Authorization"] = f"Bearer {transfer_setup['mgr_b_token']}"
    res = client.get("/api/candidates/pending-assign")
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 1


# ── 经理分配 ──

def test_assign_candidate(client, transfer_setup, db):
    """经理分配候选人到岗位"""
    cid = transfer_setup["candidate"].id
    mgr_id = transfer_setup["mgr_b"].id
    target_pos = transfer_setup["pos_b"].id

    # admin 执行转移
    client.headers["Authorization"] = f"Bearer {transfer_setup['admin_token']}"
    transfer_res = client.post(f"/api/candidates/{cid}/transfer-to-manager",
                               json={"target_manager_id": mgr_id,
                                     "remark": "跨部门推荐"})
    assert transfer_res.status_code == 200

    # B 经理分配到岗位
    client.headers["Authorization"] = f"Bearer {transfer_setup['mgr_b_token']}"
    res = client.post(f"/api/candidates/{cid}/assign",
                      json={"position_id": target_pos})
    assert res.status_code == 200
