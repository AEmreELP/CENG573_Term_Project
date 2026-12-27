"""Redis helpers that degrade safely: PostgreSQL stays the source of truth."""
import json
import logging
import time

import redis

from app.core.config import settings

log = logging.getLogger("app.redis")
_client = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=0.5, socket_connect_timeout=0.5,
                               decode_responses=True)
_down_until = 0.0


def _call(fn, default=None):
    global _down_until
    if time.monotonic() < _down_until:
        return default
    try:
        return fn(_client)
    except redis.RedisError as exc:
        _down_until = time.monotonic() + 5
        log.warning("redis unavailable, continuing without it: %s", type(exc).__name__)
        return default


def available() -> bool:
    return bool(_call(lambda r: r.ping(), False))


def cache_get(key: str):
    version = _call(lambda r: r.get("catalog:version")) or "0"
    raw = _call(lambda r: r.get(f"cache:{version}:{key}"))
    return json.loads(raw) if raw else None


def cache_set(key: str, value, ttl: int = 60) -> None:
    version = _call(lambda r: r.get("catalog:version")) or "0"
    _call(lambda r: r.setex(f"cache:{version}:{key}", ttl, json.dumps(value)))


def invalidate_catalog() -> None:
    _call(lambda r: r.incr("catalog:version"))


def set_temp(key: str, value: str, ttl: int) -> None:
    _call(lambda r: r.setex(key, ttl, value))


def get_temp(key: str) -> str | None:
    return _call(lambda r: r.get(key))


def over_rate_limit(key: str, limit: int, window: int = 60) -> bool:
    def run(r):
        count = r.incr(f"rate:{key}")
        if count == 1:
            r.expire(f"rate:{key}", window)
        return count > limit

    return bool(_call(run, False))


def wake_worker() -> None:
    _call(lambda r: r.lpush("worker:wake", "1"))


def wait_for_work(timeout: int = 5) -> None:
    result = _call(lambda r: r.blpop(["worker:wake"], timeout=0.4), "down")
    if result == "down":
        time.sleep(timeout)
    elif result is None:
        time.sleep(1)
