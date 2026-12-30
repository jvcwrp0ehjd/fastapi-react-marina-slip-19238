"""Health reporting for load balancers and the Compose verify step.

The shallow health payload stays tiny and stable. The deep payload
proves each backing service answered: a real count query against the
database engine in use and a ping against the cache backend in use,
plus process counters. No connection strings or credentials appear.
"""
from .timeutil import format_datetime, utc_now


def shallow_health(slip_count):
    return {"status": "ok", "slips": int(slip_count)}


def deep_health(settings, slip_count, owner_count, cache, metrics):
    cache_summary = cache.summary()
    database_ok = slip_count >= 0 and owner_count >= 0
    status = "ok" if database_ok and cache_summary["reachable"] else "degraded"
    return {
        "status": status,
        "server_time": format_datetime(utc_now()),
        "slips": int(slip_count),
        "owners": int(owner_count),
        "database": {
            "engine": "postgresql" if settings.uses_postgres else "sqlite",
            "reachable": database_ok,
        },
        "cache": cache_summary,
        "config": settings.public_summary(),
        "requests": metrics.snapshot(),
    }
