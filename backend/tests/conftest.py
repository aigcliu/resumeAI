"""测试配置 — 使用临时 SQLite 文件 + 测试 FastAPI 客户端"""

import sys
import os
import tempfile
from pathlib import Path

# 确保 backend 目录在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 创建临时数据库文件
_tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmpdb.close()
TEST_DB_PATH = _tmpdb.name

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database
import main as main_module
from database import Base, get_db
from models import User
from auth import hash_password, create_access_token


TEST_DATABASE_URL = f"sqlite:///{TEST_DB_PATH}"
test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# 替换所有模块中对 engine 的引用
database.engine = test_engine
main_module.engine = test_engine

app = main_module.app


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

# 全局 TestClient 实例
_raw_test_client = TestClient(app)


class UnwrappingTestClient:
    """代理 TestClient，自动解包标准响应信封 {code, message, data}"""

    def __init__(self, inner):
        self._inner = inner

    @property
    def headers(self):
        return self._inner.headers

    def _unwrap(self, response):
        if 200 <= response.status_code < 300:
            try:
                data = response.json()
                if isinstance(data, dict) and "code" in data and "data" in data:
                    inner_data = data["data"]
                    original_json = response.json
                    def patched_json(**kwargs):
                        return inner_data
                    response.json = patched_json
            except Exception:
                pass
        return response

    def get(self, *args, **kwargs):
        return self._unwrap(self._inner.get(*args, **kwargs))

    def post(self, *args, **kwargs):
        return self._unwrap(self._inner.post(*args, **kwargs))

    def put(self, *args, **kwargs):
        return self._unwrap(self._inner.put(*args, **kwargs))

    def delete(self, *args, **kwargs):
        return self._unwrap(self._inner.delete(*args, **kwargs))

    def patch(self, *args, **kwargs):
        return self._unwrap(self._inner.patch(*args, **kwargs))


_test_client = UnwrappingTestClient(_raw_test_client)


@pytest.fixture(scope="function", autouse=True)
def setup_db():
    """每个测试函数前创建表，测试后销毁"""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db():
    """获取测试数据库 session"""
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    """未认证的测试客户端"""
    _test_client.headers.clear()
    return _test_client


@pytest.fixture
def admin_user(db):
    """创建并返回管理员用户"""
    user = User(
        username="testadmin",
        password_hash=hash_password("admin123"),
        role="admin",
        display_name="测试管理员",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def leader_user(db):
    """创建并返回 Leader 用户"""
    user = User(
        username="testleader",
        password_hash=hash_password("leader123"),
        role="leader",
        display_name="测试Leader",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def admin_token(admin_user):
    """管理员 JWT Token"""
    return create_access_token({"user_id": admin_user.id, "role": "admin"})


@pytest.fixture
def leader_token(leader_user):
    """Leader JWT Token"""
    return create_access_token({"user_id": leader_user.id, "role": "leader"})


@pytest.fixture
def admin_client(client, admin_token):
    """已认证的管理员客户端"""
    client.headers["Authorization"] = f"Bearer {admin_token}"
    return client


@pytest.fixture
def leader_client(client, leader_token):
    """已认证的 Leader 客户端"""
    client.headers["Authorization"] = f"Bearer {leader_token}"
    return client
