"""通知 API：获取、标记已读"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from models import User, Notification
from dependencies import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["通知"])


class NotificationOut(BaseModel):
    id: int
    title: str
    content: str | None = None
    link: str | None = None
    is_read: bool
    created_at: str


class NotificationListResponse(BaseModel):
    unread_count: int
    items: list[NotificationOut]


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的通知列表"""
    unread_count = db.query(func.count(Notification.id)).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).scalar()

    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return NotificationListResponse(
        unread_count=unread_count,
        items=[NotificationOut(
            id=n.id, title=n.title, content=n.content,
            link=n.link, is_read=n.is_read,
            created_at=n.created_at.isoformat(),
        ) for n in items],
    )


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, db: Session = Depends(get_db),
              current_user: User = Depends(get_current_user)):
    """标记通知已读"""
    n = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()
    if n:
        n.is_read = True
        db.commit()
    return {"message": "ok"}


@router.post("/read-all")
def mark_all_read(db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    """标记所有通知已读"""
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).update({"is_read": True})
    db.commit()
    return {"message": "ok"}


@router.delete("/{notification_id}")
def delete_notification(notification_id: int, db: Session = Depends(get_db),
                        current_user: User = Depends(get_current_user)):
    """删除单条通知"""
    n = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == current_user.id,
    ).first()
    if n:
        db.delete(n)
        db.commit()
    return {"message": "ok"}


@router.delete("")
def clear_all_notifications(db: Session = Depends(get_db),
                            current_user: User = Depends(get_current_user)):
    """清空所有通知"""
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
    ).delete()
    db.commit()
    return {"message": "ok"}


def send_notification(db: Session, user_id: int, title: str, content: str = "", link: str = ""):
    """向后兼容：委托给 services.notification_service"""
    from services.notification_service import send_notification as _send
    _send(db, user_id, title, content, link)
