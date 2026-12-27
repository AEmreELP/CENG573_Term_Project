from __future__ import annotations

import json
import time
from threading import Lock
from typing import Any

import redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("nexacommerce.redis")


class CacheManager:
    """Redis-backed cache and transient checkout-state manager with resilient in-memory fallback."""

    def __init__(self) -> None:
        self._client: redis.Redis | None = None
        self._last_fail_ts: float = 0.0
        self._retry_cooldown: float = 15.0
        self._memory_store: dict[str, tuple[float, str]] = {}
        self._lock = Lock()

    def _get_client(self) -> redis.Redis | None:
        now = time.monotonic()
        if self._client is None:
            if now - self._last_fail_ts < self._retry_cooldown:
                return None
            try:
                client = redis.Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
                client.ping()
                self._client = client
            except Exception:
                self._last_fail_ts = now
                self._client = None
        return self._client

    def ping(self) -> tuple[bool, str]:
        client = self._get_client()
        if client is None:
            return False, "fallback_in_memory"
        try:
            client.ping()
            return True, "connected"
        except RedisError:
            self._client = None
            self._last_fail_ts = time.monotonic()
            return False, "fallback_in_memory"

    def get_json(self, key: str) -> Any | None:
        client = self._get_client()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(raw) if raw is not None else None
            except (RedisError, ValueError):
                self._client = None
                self._last_fail_ts = time.monotonic()

        with self._lock:
            entry = self._memory_store.get(key)
            if not entry:
                return None
            expires_at, raw_val = entry
            if expires_at < time.monotonic():
                self._memory_store.pop(key, None)
                return None
            try:
                return json.loads(raw_val)
            except ValueError:
                return None

    def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        serialized = json.dumps(value, default=str)
        client = self._get_client()
        if client is not None:
            try:
                client.setex(key, ttl_seconds, serialized)
                return
            except RedisError:
                self._client = None
                self._last_fail_ts = time.monotonic()

        with self._lock:
            self._memory_store[key] = (time.monotonic() + ttl_seconds, serialized)

    def delete(self, key: str) -> None:
        client = self._get_client()
        if client is not None:
            try:
                client.delete(key)
            except RedisError:
                self._client = None
                self._last_fail_ts = time.monotonic()
        with self._lock:
            self._memory_store.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> int:
        removed = 0
        client = self._get_client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*", count=100))
                if keys:
                    removed += int(client.delete(*keys))
            except RedisError:
                self._client = None
                self._last_fail_ts = time.monotonic()

        with self._lock:
            matching = [k for k in self._memory_store if k.startswith(prefix)]
            for k in matching:
                self._memory_store.pop(k, None)
                removed += 1
        return removed

    def clear_all(self) -> None:
        with self._lock:
            self._memory_store.clear()


cache_manager = CacheManager()
