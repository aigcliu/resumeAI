"""通知服务：统一的通知发送工具"""

from sqlalchemy.orm import Session
from models import Notification


def send_notification(db: Session, user_id: int, title: str, content: str = "", link: str = ""):
    """发送通知工具函数（供其他模块调用）
    注意：只做 flush 不做 commit，由调用方统一 commit
    """
    n = Notification(user_id=user_id, title=title, content=content, link=link)
    db.add(n)
    db.flush()  # 获取 n.id，不 commit
    # SSE 实时推送
    from services.event_bus import event_bus
    event_bus.publish(user_id, "new_notification", {
        "id": n.id, "title": title, "content": content, "link": link,
    })
