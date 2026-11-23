"""轻量级事件总线 — 支持 SSE 实时推送（线程安全）"""

import asyncio
import logging
import threading
from collections import defaultdict

logger = logging.getLogger("event_bus")


class EventBus:
    """简单的内存事件总线，支持 SSE 推送（线程安全）"""

    def __init__(self):
        self._subscribers: dict[int, list[asyncio.Queue]] = defaultdict(list)
        self._lock = threading.Lock()

    def subscribe(self, user_id: int) -> asyncio.Queue:
        q = asyncio.Queue()
        with self._lock:
            self._subscribers[user_id].append(q)
        return q

    def unsubscribe(self, user_id: int, q: asyncio.Queue):
        with self._lock:
            subs = self._subscribers.get(user_id, [])
            try:
                subs.remove(q)
            except ValueError:
                pass

    def publish(self, user_id: int, event_type: str, data: dict):
        """向指定用户推送事件（线程安全，可从后台线程调用）"""
        msg = {"type": event_type, "data": data}
        with self._lock:
            queues = list(self._subscribers.get(user_id, []))
        for q in queues:
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.call_soon_threadsafe(q.put_nowait, msg)
                else:
                    q.put_nowait(msg)
            except (asyncio.QueueFull, RuntimeError):
                pass

    def broadcast(self, event_type: str, data: dict):
        """向所有在线用户推送事件"""
        msg = {"type": event_type, "data": data}
        with self._lock:
            all_queues = [(uid, list(qs)) for uid, qs in self._subscribers.items()]
        for _uid, queues in all_queues:
            for q in queues:
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        loop.call_soon_threadsafe(q.put_nowait, msg)
                    else:
                        q.put_nowait(msg)
                except (asyncio.QueueFull, RuntimeError):
                    pass


event_bus = EventBus()
