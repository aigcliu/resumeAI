"""通知模块测试"""

import pytest
from models import User, Notification
from auth import hash_password, create_access_token


@pytest.fixture
def notif_user(db):
    user = User(username="notifuser", password_hash=hash_password("n123"),
                role="member", display_name="通知用户")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def notif_token(notif_user):
    return create_access_token({"user_id": notif_user.id, "role": "member"})


@pytest.fixture
def notif_client(client, notif_token):
    client.headers["Authorization"] = f"Bearer {notif_token}"
    return client


@pytest.fixture
def sample_notifications(db, notif_user):
    """创建 5 条通知，其中 3 条未读"""
    notifs = []
    for i in range(5):
        n = Notification(
            user_id=notif_user.id,
            title=f"通知{i}",
            content=f"内容{i}",
            link=f"/test/{i}",
            is_read=(i >= 3),
        )
        db.add(n)
        notifs.append(n)
    db.commit()
    for n in notifs:
        db.refresh(n)
    return notifs


def test_list_notifications(notif_client, sample_notifications):
    """获取通知列表"""
    res = notif_client.get("/api/notifications")
    assert res.status_code == 200
    data = res.json()
    assert data["unread_count"] == 3
    assert len(data["items"]) == 5


def test_list_notifications_pagination(notif_client, sample_notifications):
    """通知分页"""
    res = notif_client.get("/api/notifications", params={"page": 1, "page_size": 2})
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) == 2
    assert data["unread_count"] == 3  # 总未读数不受分页影响


def test_list_notifications_empty(notif_client):
    """无通知时返回空列表"""
    res = notif_client.get("/api/notifications")
    assert res.status_code == 200
    data = res.json()
    assert data["unread_count"] == 0
    assert data["items"] == []


def test_mark_read(notif_client, sample_notifications):
    """标记单条通知已读"""
    nid = sample_notifications[0].id
    res = notif_client.post(f"/api/notifications/{nid}/read")
    assert res.status_code == 200

    # 验证未读数减少
    res2 = notif_client.get("/api/notifications")
    assert res2.json()["unread_count"] == 2


def test_mark_read_nonexistent(notif_client):
    """标记不存在的通知不报错"""
    res = notif_client.post("/api/notifications/99999/read")
    assert res.status_code == 200


def test_mark_all_read(notif_client, sample_notifications):
    """标记所有通知已读"""
    res = notif_client.post("/api/notifications/read-all")
    assert res.status_code == 200

    res2 = notif_client.get("/api/notifications")
    assert res2.json()["unread_count"] == 0


def test_delete_notification(notif_client, sample_notifications):
    """删除单条通知"""
    nid = sample_notifications[0].id
    res = notif_client.delete(f"/api/notifications/{nid}")
    assert res.status_code == 200

    res2 = notif_client.get("/api/notifications")
    assert len(res2.json()["items"]) == 4


def test_delete_nonexistent_notification(notif_client):
    """删除不存在的通知不报错"""
    res = notif_client.delete("/api/notifications/99999")
    assert res.status_code == 200


def test_clear_all_notifications(notif_client, sample_notifications):
    """清空所有通知"""
    res = notif_client.delete("/api/notifications")
    assert res.status_code == 200

    res2 = notif_client.get("/api/notifications")
    assert res2.json()["unread_count"] == 0
    assert res2.json()["items"] == []


def test_notification_isolation(notif_client, db, sample_notifications):
    """用户只能看到自己的通知"""
    other = User(username="other", password_hash=hash_password("o"),
                 role="member", display_name="其他")
    db.add(other)
    db.commit()
    db.refresh(other)
    db.add(Notification(user_id=other.id, title="他人通知"))
    db.commit()

    # 当前用户看不到他人通知
    res = notif_client.get("/api/notifications")
    assert all("他人通知" != n["title"] for n in res.json()["items"])
