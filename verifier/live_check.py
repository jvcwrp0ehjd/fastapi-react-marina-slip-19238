"""Cross container live check for the Compose stack.

Runs inside the verify container on the internal network and talks to
the api, db and cache containers by service name. Beyond HTTP checks
against the api, it performs real infrastructure read and write work
with the same pinned drivers the api uses: it creates a probe table
in the live PostgreSQL database, inserts a row and reads the count
back through pg8000, and it writes and reads a probe key in the live
Redis cache through redis-py. The deep health endpoint additionally
proves the api itself reached PostgreSQL and Redis, because it
reports the engine and cache backend that answered.
"""
import json
import os
import socket
import sys
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

API_URL = os.environ.get("API_URL", "http://api:8000").rstrip("/")
DB_HOST = os.environ.get("DB_HOST", "db")
DB_PORT = int(os.environ.get("DB_PORT", "5432"))
CACHE_HOST = os.environ.get("CACHE_HOST", "cache")
CACHE_PORT = int(os.environ.get("CACHE_PORT", "6379"))
DATABASE_URL = os.environ.get("DATABASE_URL", "")
REDIS_URL = os.environ.get("REDIS_URL", "")


def get_json(path):
    request = urllib.request.Request(
        API_URL + path, headers={"accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def get_text(path):
    with urllib.request.urlopen(API_URL + path, timeout=10) as response:
        return response.status, response.read().decode("utf-8", "replace")


def check_tcp(host, port, label):
    with socket.create_connection((host, port), timeout=5):
        print(label + " tcp reachable at " + host + ":" + str(port))


def check_cache_ping():
    with socket.create_connection((CACHE_HOST, CACHE_PORT), timeout=5) as sock:
        sock.sendall(b"*1\r\n$4\r\nPING\r\n")
        reply = sock.recv(64)
    if b"PONG" not in reply:
        raise AssertionError("cache ping reply was " + repr(reply))
    print("cache RESP ping answered PONG")


def check_live_postgres():
    """Create a probe table in live PostgreSQL, write and read back."""
    import pg8000.dbapi

    parsed = urlparse(DATABASE_URL)
    conn = pg8000.dbapi.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.hostname or DB_HOST,
        port=parsed.port or DB_PORT,
        database=(parsed.path or "/marina").lstrip("/"),
    )
    try:
        cursor = conn.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS live_probe_events ("
            "id SERIAL PRIMARY KEY, note TEXT NOT NULL, "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        cursor.execute(
            "INSERT INTO live_probe_events (note) VALUES (%s)",
            ("live check " + datetime.now(timezone.utc).isoformat(),),
        )
        cursor.execute("SELECT COUNT(*) FROM live_probe_events")
        count = int(cursor.fetchone()[0])
        cursor.execute("SELECT COUNT(*) FROM slips")
        slips = int(cursor.fetchone()[0])
        conn.commit()
    finally:
        conn.close()
    assert count >= 1, count
    assert slips == 24, slips
    print(
        "live postgres write ok, probe rows="
        + str(count)
        + " slips="
        + str(slips)
    )


def check_live_redis():
    """Write and read back a probe key in the live Redis cache."""
    import redis

    client = redis.from_url(REDIS_URL, socket_connect_timeout=5)
    stamp = datetime.now(timezone.utc).isoformat()
    client.set("marina:live-probe", stamp)
    value = client.get("marina:live-probe")
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    assert value == stamp, value
    runs = int(client.incr("marina:live-probe-count"))
    print("live redis write ok, probe key read back, runs=" + str(runs))


def main():
    status, health = get_json("/health")
    assert status == 200 and health["status"] == "ok", health
    assert health["slips"] == 24, health
    print("api health ok, slips=" + str(health["slips"]))

    status, deep = get_json("/health/deep")
    assert status == 200, deep
    assert deep["database"]["engine"] == "postgresql", deep
    assert deep["database"]["reachable"] is True, deep
    assert deep["cache"]["backend"] == "redis", deep
    assert deep["cache"]["reachable"] is True, deep
    assert deep["owners"] == 48, deep
    print("api deep health ok, database=postgresql cache=redis owners=48")

    status, catalog = get_json("/slips")
    assert status == 200 and len(catalog["slips"]) == 24, catalog
    assert catalog["slips"][0]["code"] == "A01", catalog["slips"][0]
    print("catalog ok, first slip A01")

    status, summary = get_json("/catalog/summary")
    assert status == 200 and summary["slip_count"] == 24, summary
    assert len(summary["docks"]) == 4, summary
    print("catalog summary ok, docks=4")

    status, owner = get_json("/owners/1")
    assert status == 200 and owner["balance"] == "1000.00", owner
    print("owner 1 balance ok")

    status, index = get_text("/")
    assert status == 200 and 'id="root"' in index, index[:200]
    print("frontend index served")

    check_tcp(DB_HOST, DB_PORT, "db")
    check_cache_ping()
    check_live_postgres()
    check_live_redis()
    print("LIVE CHECK PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("LIVE CHECK FAIL: %s: %s" % (type(exc).__name__, exc))
        sys.exit(1)
