import json
import logging
from threading import Lock
import time
from typing import Any, Optional
import redis
from app.core.config import get_settings

logger = logging.getLogger("nexacommerce.redis")


class ResilientCacheClient:
    """Redis cache wrapper with automatic in-memory TTL fallback when Redis is unavailable."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client: Optional[redis.Redis] = None
        self._fallback_store: dict[str, tuple[float, str]] = {}
        self._lock = Lock()
        self._last_ping_failed_at: float = 0.0

    def _get_redis(self) -> Optional[redis.Redis]:
        if time.time() - self._last_ping_failed_at < 5.0:
            return None
        try:
            if self._client is None:
                self._client = redis.Redis.from_url(
                    self._settings.REDIS_URL,
                    socket_connect_timeout=0.75,
                    socket_timeout=0.75,
                    decode_responses=True,
                )
            self._client.ping()
            return self._client
        except Exception as exc:
            self._last_ping_failed_at = time.time()
            logger.debug("Redis unavailable, using in-memory fallback: %s", exc)
            return None

    def get_json(self, key: str) -> Optional[Any]:
        r = self._get_redis()
        if r is not None:
            try:
                raw = r.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception as exc:
                logger.warning("Redis GET error for %s: %s", key, exc)

        with self._lock:
            entry = self._fallback_store.get(key)
            if not entry:
                return None
            expires_at, payload = entry
            if expires_at < time.time():
                self._fallback_store.pop(key, None)
                return None
            return json.loads(payload)

    def set_json(self, key: str, value: Any, ttl_seconds: int = 120) -> None:
        serialized = json.dumps(value, default=str)
        r = self._get_redis()
        if r is not None:
            try:
                r.setex(key, ttl_seconds, serialized)
                return
            except Exception as exc:
                logger.warning("Redis SETEX error for %s: %s", key, exc)

        with self._lock:
            self._fallback_store[key] = (time.time() + ttl_seconds, serialized)

    def delete_key(self, key: str) -> None:
        r = self._get_redis()
        if r is not None:
            try:
                r.delete(key)
            except (redis.RedisError, OSError) as exc:
                logger.debug("Redis DELETE fallback for %s: %s", key, exc)
        with self._lock:
            self._fallback_store.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> None:
        r = self._get_redis()
        if r is not None:
            try:
                keys = list(r.scan_iter(match=f"{prefix}*"))
                if keys:
                    r.delete(*keys)
            except Exception as exc:
                logger.debug("Redis prefix invalidation fallback: %s", exc)

        with self._lock:
            to_remove = [k for k in self._fallback_store if k.startswith(prefix)]
            for k in to_remove:
                self._fallback_store.pop(k, None)

    def health_status(self) -> dict[str, Any]:
        r = self._get_redis()
        if r is not None:
            return {"connected": True, "backend": "redis", "url": self._settings.REDIS_URL}
        return {"connected": False, "backend": "memory_fallback", "degraded": True}


cache_client = ResilientCacheClient()
