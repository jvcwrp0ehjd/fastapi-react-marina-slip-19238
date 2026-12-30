"""Runtime configuration for the marina service.

Settings come from environment variables so the same code runs in three
places without edits: the offline verifier with a temporary SQLite file,
a developer laptop with a local database file, and the Compose stack
where PostgreSQL and Redis live in sibling containers. Secret bearing
values are never included in the public summary returned to callers.
"""
import os
from dataclasses import dataclass


def _int_env(name, default, minimum, maximum):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _bool_env(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    sqlite_path: str
    catalog_cache_ttl_seconds: int
    request_body_limit_bytes: int
    page_size_default: int
    page_size_maximum: int
    force_fallback_transport: bool
    log_level: str

    @property
    def uses_postgres(self):
        return self.database_url.startswith(("postgres://", "postgresql://"))

    @property
    def uses_redis(self):
        return self.redis_url.startswith(("redis://", "rediss://"))

    def public_summary(self):
        return {
            "database": "postgresql" if self.uses_postgres else "sqlite",
            "cache": "redis" if self.uses_redis else "memory",
            "catalog_cache_ttl_seconds": self.catalog_cache_ttl_seconds,
            "page_size_default": self.page_size_default,
            "page_size_maximum": self.page_size_maximum,
        }


def load_settings(sqlite_path=None):
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "").strip(),
        redis_url=os.environ.get("REDIS_URL", "").strip(),
        sqlite_path=sqlite_path or os.environ.get("MARINA_DB", "marina.db"),
        catalog_cache_ttl_seconds=_int_env("MARINA_CATALOG_TTL", 30, 0, 3600),
        request_body_limit_bytes=_int_env(
            "MARINA_BODY_LIMIT", 65536, 1024, 1048576
        ),
        page_size_default=_int_env("MARINA_PAGE_SIZE", 20, 1, 100),
        page_size_maximum=_int_env("MARINA_PAGE_MAX", 100, 1, 500),
        force_fallback_transport=_bool_env("MARINA_FORCE_FALLBACK"),
        log_level=os.environ.get("MARINA_LOG_LEVEL", "INFO").upper(),
    )
