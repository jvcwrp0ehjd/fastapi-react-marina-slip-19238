"""Cross container live check for the Compose stack.

Runs inside the verify container on the internal network and talks to
the api, db and cache containers by service name. Beyond HTTP checks
against the api, it performs real infrastructure read and write work
with the same pinned drivers the api uses: it creates a probe table
in the live PostgreSQL database, inserts a row and reads the count
back through pg8000, and it writes and reads a probe key in the live
Redis cache through redis-py. It then exercises the booking contract
end to end against the live api: availability, reservation creation,
overlap rejection, early cancellation with a full refund, and a
statement whose ledger reconciles with the owner balance. That last
part is what separates a finished implementation from the starting
baseline, whose booking endpoints answer 501, so this check must
fail on the baseline and pass only once booking really works. The
deep health endpoint additionally proves the api itself reached
PostgreSQL and Redis, because it reports the engine and cache
backend that answered.
"""
import json
import os
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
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


def post_json(path, payload):
    request = urllib.request.Request(
        API_URL + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(
                response.read().decode("utf-8")
            )
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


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
    return runs


def check_booking_flow(runs):
    """Exercise availability, booking, overlap, cancel, statement.

    The slot moves one week per verify run, keyed by the Redis probe
    counter, so rerunning against a persistent volume never collides
    with a stay an earlier run left behind. Cancellation is early,
    so the refund is full and the owner balance is restored.
    """
    arrive = datetime(2028, 1, 3, 12, 0, 0) + timedelta(weeks=runs)
    depart = arrive + timedelta(days=2)
    booked_at = arrive - timedelta(days=7)
    arrive_text = arrive.isoformat()
    depart_text = depart.isoformat()
    query = urllib.parse.urlencode(
        {"arrive_at": arrive_text, "depart_at": depart_text}
    )
    status, availability = get_json("/slips/1/availability?" + query)
    assert status == 200 and availability["available"] is True, availability
    print("live availability ok for " + arrive_text)

    payload = {
        "owner_id": 1,
        "slip_id": 1,
        "vessel_name": "Live Probe",
        "vessel_length_m": 10,
        "vessel_beam_m": 3.5,
        "vessel_draft_m": 1.8,
        "power_amps": 50,
        "arrive_at": arrive_text,
        "depart_at": depart_text,
        "now": booked_at.isoformat(),
    }
    status, created = post_json("/reservations", payload)
    assert status == 201, created
    assert created["arrive_at"] == arrive_text, created
    print(
        "live booking ok, reservation="
        + str(created["id"])
        + " total="
        + created["total"]
    )

    status, availability = get_json("/slips/1/availability?" + query)
    assert status == 200 and availability["available"] is False, availability
    status, overlap = post_json("/reservations", payload)
    assert status == 409, overlap
    print("live overlap rejected with 409")

    status, fetched = get_json("/reservations/" + str(created["id"]))
    assert status == 200 and fetched["id"] == created["id"], fetched

    cancel_at = (arrive - timedelta(days=6)).isoformat()
    status, cancelled = post_json(
        "/reservations/" + str(created["id"]) + "/cancel",
        {"now": cancel_at},
    )
    assert status == 200, cancelled
    assert cancelled["refund"] == created["total"], cancelled
    assert cancelled["late_cancel_fee"] == "0.00", cancelled
    print("live early cancel ok, refund=" + cancelled["refund"])

    month = booked_at.strftime("%Y-%m")
    status, statement = get_json("/owners/1/statement?month=" + month)
    assert status == 200, statement
    assert statement["ledger_matches_balance"] is True, statement
    print("live statement ok, ledger matches balance for " + month)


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
    runs = check_live_redis()
    check_booking_flow(runs)
    print("LIVE CHECK PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("LIVE CHECK FAIL: %s: %s" % (type(exc).__name__, exc))
        sys.exit(1)
