"""轻量级事件总线 — 支持 SSE 实时推送"""

import asyncio
import logging
from collections import defaultdict

logger = logging.getLogger("event_bus")


class EventBus:
    """简单的内存事件总线，支持 SSE 推送"""

    def __init__(self):
        self._subscribers: dict[int, list[asyncio.Queue]] = defaultdict(list)

    def subscribe(self, user_id: int) -> asyncio.Queue:
        q = asyncio.Queue()
        self._subscribers[user_id].append(q)
        return q

    def unsubscribe(self, user_id: int, q: asyncio.Queue):
        if q in self._subscribers[user_id]:
            self._subscribers[user_id].remove(q)

    def publish(self, user_id: int, event_type: str, data: dict):
        """向指定用户推送事件"""
        msg = {"type": event_type, "data": data}
        for q in self._subscribers.get(user_id, []):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    def broadcast(self, event_type: str, data: dict):
        """向所有在线用户推送事件"""
        msg = {"type": event_type, "data": data}
        for user_id, queues in self._subscribers.items():
            for q in queues:
                try:
                    q.put_nowait(msg)
                except asyncio.QueueFull:
                    pass


event_bus = EventBus()
