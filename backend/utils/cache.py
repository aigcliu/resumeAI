"""TTL 缓存工具：为重型查询端点提供短时缓存"""

import threading
from cachetools import TTLCache

# Analytics 缓存：5 分钟 TTL，最多 50 个不同参数组合
_analytics_cache = TTLCache(maxsize=50, ttl=300)
_analytics_lock = threading.Lock()

# Stats 缓存：2 分钟 TTL
_stats_cache = TTLCache(maxsize=50, ttl=120)
_stats_lock = threading.Lock()


def get_analytics(key):
    with _analytics_lock:
        return _analytics_cache.get(key)


def set_analytics(key, value):
    with _analytics_lock:
        _analytics_cache[key] = value


def invalidate_analytics():
    with _analytics_lock:
        _analytics_cache.clear()


def get_stats(key):
    with _stats_lock:
        return _stats_cache.get(key)


def set_stats(key, value):
    with _stats_lock:
        _stats_cache[key] = value


def invalidate_stats():
    with _stats_lock:
        _stats_cache.clear()


# HR Dashboard 缓存：2 分钟 TTL
_hr_dashboard_cache = TTLCache(maxsize=50, ttl=120)
_hr_dashboard_lock = threading.Lock()


def get_hr_dashboard(key):
    with _hr_dashboard_lock:
        return _hr_dashboard_cache.get(key)


def set_hr_dashboard(key, value):
    with _hr_dashboard_lock:
        _hr_dashboard_cache[key] = value


def invalidate_hr_dashboard():
    with _hr_dashboard_lock:
        _hr_dashboard_cache.clear()


def invalidate_all():
    invalidate_analytics()
    invalidate_stats()
    invalidate_hr_dashboard()
