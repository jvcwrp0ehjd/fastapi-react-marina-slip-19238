"""Structured logging and lightweight request counters.

Counters live in process memory and are exposed through the deep
health endpoint. They are operational signals only; no business rule
reads them.
"""
import json
import logging
import threading
import time
import uuid


def configure_logging(level_name):
    level = getattr(logging, str(level_name).upper(), logging.INFO)
    logger = logging.getLogger("marina")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


def new_request_id():
    return uuid.uuid4().hex[:16]


class RequestMetrics:
    def __init__(self):
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._total = 0
        self._by_status = {}
        self._by_route = {}
        self._duration_ms_total = 0.0

    def record(self, route, status, duration_ms):
        with self._lock:
            self._total += 1
            self._duration_ms_total += duration_ms
            status_key = str(int(status) // 100) + "xx"
            self._by_status[status_key] = self._by_status.get(status_key, 0) + 1
            self._by_route[route] = self._by_route.get(route, 0) + 1

    def snapshot(self):
        with self._lock:
            average = 0.0
            if self._total:
                average = self._duration_ms_total / self._total
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 3),
                "total": self._total,
                "by_status_class": dict(self._by_status),
                "by_route": dict(self._by_route),
                "average_duration_ms": round(average, 3),
            }


def log_event(logger, event, **fields):
    record = {"event": event}
    record.update(fields)
    logger.info(json.dumps(record, sort_keys=True, default=str))
