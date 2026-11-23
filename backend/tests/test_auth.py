"""认证模块测试"""


def test_login_success(client, admin_user):
    """测试正确用户名密码登录"""
    res = client.post("/api/auth/login", json={"username": "testadmin", "password": "admin123"})
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["user"]["username"] == "testadmin"
    assert data["user"]["role"] == "admin"


def test_login_wrong_password(client, admin_user):
    """测试错误密码"""
    res = client.post("/api/auth/login", json={"username": "testadmin", "password": "wrong"})
    assert res.status_code == 401


def test_login_nonexistent_user(client):
    """测试不存在的用户"""
    res = client.post("/api/auth/login", json={"username": "nobody", "password": "123"})
    assert res.status_code == 401


def test_get_me(admin_client, admin_user):
    """测试获取当前用户信息"""
    res = admin_client.get("/api/auth/me")
    assert res.status_code == 200
    assert res.json()["username"] == "testadmin"


def test_get_me_unauthorized(client):
    """测试未认证访问"""
    res = client.get("/api/auth/me")
    assert res.status_code == 403  # HTTPBearer returns 403 when no token


def test_create_user_as_admin(admin_client):
    """管理员创建 member 用户"""
    res = admin_client.post("/api/auth/users", json={
        "username": "newmember", "password": "pass123",
        "role": "member", "display_name": "新成员",
    })
    assert res.status_code == 200
    assert res.json()["username"] == "newmember"
    assert res.json()["role"] == "member"


def test_create_leader_requires_direction(admin_client):
    """创建 leader 必须指定 direction_id"""
    res = admin_client.post("/api/auth/users", json={
        "username": "newleader", "password": "pass123",
        "role": "leader", "display_name": "新Leader",
    })
    assert res.status_code == 400


def test_create_user_as_leader_forbidden(leader_client):
    """Leader 创建 admin 用户被拒"""
    res = leader_client.post("/api/auth/users", json={
        "username": "hacker", "password": "pass",
        "role": "admin", "display_name": "黑客",
    })
    assert res.status_code == 400  # 角色校验先于权限校验


def test_create_duplicate_user(admin_client, leader_user):
    """不能创建重复用户名"""
    res = admin_client.post("/api/auth/users", json={
        "username": "testleader", "password": "pass",
        "role": "leader", "display_name": "重复",
    })
    assert res.status_code == 400


def test_list_users(admin_client, admin_user, leader_user):
    """管理员查看用户列表"""
    res = admin_client.get("/api/auth/users")
    assert res.status_code == 200
    assert len(res.json()) >= 2


def test_list_users_as_leader_allowed(leader_client, leader_user):
    """Leader 可以查看用户列表（用于岗位授权选人）"""
    res = leader_client.get("/api/auth/users")
    assert res.status_code == 200
    assert len(res.json()) >= 1
