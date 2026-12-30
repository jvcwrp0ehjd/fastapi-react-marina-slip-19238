"""Catalog cache with a Redis backend and a memory fallback.

The slip catalog changes rarely, so list reads go through a short lived
cache. In the Compose stack REDIS_URL points at the cache container and
the redis-py driver performs real network round trips. Offline runs
have no Redis server, so an in process dictionary with the same
interface keeps behaviour deterministic. Cache failures never break a
catalog read; they are reported through the health summary instead.
"""
import copy
import json
import threading
import time


class MemoryCache:
    backend = "memory"

    def __init__(self):
        self._values = {}
        self._lock = threading.Lock()

    def get_json(self, key):
        now = time.monotonic()
        with self._lock:
            entry = self._values.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if expires_at <= now:
                del self._values[key]
                return None
            return copy.deepcopy(payload)

    def set_json(self, key, payload, ttl_seconds):
        if ttl_seconds <= 0:
            return False
        with self._lock:
            self._values[key] = (
                time.monotonic() + ttl_seconds,
                copy.deepcopy(payload),
            )
        return True

    def delete(self, key):
        with self._lock:
            self._values.pop(key, None)
        return True

    def ping(self):
        return True


class RedisCache:
    backend = "redis"

    def __init__(self, redis_url):
        import redis

        self._client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
            decode_responses=True,
        )

    def get_json(self, key):
        raw = self._client.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    def set_json(self, key, payload, ttl_seconds):
        if ttl_seconds <= 0:
            return False
        return bool(
            self._client.set(key, json.dumps(payload), ex=int(ttl_seconds))
        )

    def delete(self, key):
        return bool(self._client.delete(key))

    def ping(self):
        return bool(self._client.ping())


class CatalogCache:
    """Fail soft wrapper used by the service layer."""

    def __init__(self, settings):
        self._ttl = settings.catalog_cache_ttl_seconds
        self._impl = MemoryCache()
        self._configured_backend = "memory"
        self._last_error = None
        if settings.uses_redis:
            self._configured_backend = "redis"
            try:
                self._impl = RedisCache(settings.redis_url)
            except Exception as exc:
                self._last_error = type(exc).__name__
                self._impl = MemoryCache()

    @property
    def backend(self):
        return self._impl.backend

    def _guard(self, operation, fallback):
        try:
            return operation()
        except Exception as exc:
            self._last_error = type(exc).__name__
            return fallback

    def get(self, key):
        return self._guard(lambda: self._impl.get_json(key), None)

    def put(self, key, payload):
        return self._guard(
            lambda: self._impl.set_json(key, payload, self._ttl), False
        )

    def invalidate(self, key):
        return self._guard(lambda: self._impl.delete(key), False)

    def summary(self):
        reachable = False
        try:
            reachable = bool(self._impl.ping())
        except Exception as exc:
            self._last_error = type(exc).__name__
        return {
            "backend": self._impl.backend,
            "configured_backend": self._configured_backend,
            "reachable": reachable,
            "ttl_seconds": self._ttl,
            "last_error": self._last_error,
        }
