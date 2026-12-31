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
statement whose ledger reconciles with the owner balance. It then runs the full contract
against the live stack: vessel fit 422, cross season pricing with
the 73.00 dockage case, adjacent half open stays, the PostgreSQL
reservations_no_overlap GiST exclusion constraint, insufficient
credit 402, concurrent bookings that never overdraw, the 25
percent late cancel fee inside 24 hours and a repeat cancel 409.
That booking work is what separates a finished implementation from the starting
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
import threading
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


def book(payload):
    return post_json("/reservations", payload)


def cancel(reservation_id, now_text):
    return post_json(
        "/reservations/" + str(reservation_id) + "/cancel",
        {"now": now_text},
    )


def stay_payload(arrive, depart, **overrides):
    payload = {
        "owner_id": 1,
        "slip_id": 1,
        "vessel_name": "Live Probe",
        "vessel_length_m": 10,
        "vessel_beam_m": 3.5,
        "vessel_draft_m": 1.8,
        "power_amps": 50,
        "arrive_at": arrive.isoformat(),
        "depart_at": depart.isoformat(),
        "now": (arrive - timedelta(days=7)).isoformat(),
    }
    payload.update(overrides)
    return payload


def fresh_owner(runs, balance_cents):
    """Insert a one run owner with an opening ledger row in live PG."""
    import pg8000.dbapi

    parsed = urlparse(DATABASE_URL)
    owner_id = 910000 + runs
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
            "INSERT INTO owners (id, display_name, balance_cents, version)"
            " VALUES (%s, %s, %s, 0)"
            " ON CONFLICT (id) DO UPDATE SET"
            " balance_cents = EXCLUDED.balance_cents",
            (owner_id, "Live Probe Owner", balance_cents),
        )
        cursor.execute(
            "DELETE FROM ledger WHERE owner_id = %s", (owner_id,)
        )
        cursor.execute(
            "INSERT INTO ledger (owner_id, reservation_id, kind,"
            " amount_cents, balance_after_cents, created_at, memo)"
            " VALUES (%s, NULL, 'opening_credit', %s, %s,"
            " '2026-06-01T09:00:00', 'live probe fixture')",
            (owner_id, balance_cents, balance_cents),
        )
        conn.commit()
    finally:
        conn.close()
    return owner_id


def check_gist_exclusion(arrive, depart):
    """A direct overlapping insert must hit the GiST constraint."""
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
        try:
            cursor.execute(
                "INSERT INTO reservations (slip_id, owner_id,"
                " vessel_name, vessel_length_m, vessel_beam_m,"
                " vessel_draft_m, power_amps, arrive_at, depart_at,"
                " nights, dockage_cents, power_cents, total_cents,"
                " status, created_at) VALUES (1, 1, 'Direct Insert',"
                " 10, 3.5, 1.8, 50, %s, %s, 2, 8400, 2900, 11300,"
                " 'confirmed', '2026-07-01T09:00:00')",
                (arrive.isoformat(), depart.isoformat()),
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            assert "reservations_no_overlap" in str(exc), exc
            print("live gist exclusion ok, direct overlap rejected")
            return
        raise AssertionError("direct overlapping insert was accepted")
    finally:
        conn.close()


def check_live_contracts(runs):
    base = datetime(2028, 1, 3, 12, 0, 0) + timedelta(weeks=runs + 520)

    # Vessel fit gate against the live api.
    status, body = book(stay_payload(
        base, base + timedelta(days=2), vessel_length_m=12.5))
    assert status == 422 and body["code"] == "vessel_does_not_fit", body
    print("live vessel fit rejected with 422 vessel_does_not_fit")

    # Cross season pricing: one shoulder night, one peak night.
    arrive = datetime(2035 + runs, 5, 31, 12, 0, 0)
    depart = arrive + timedelta(days=2)
    status, created = book(stay_payload(
        arrive, depart, power_amps=30,
        now=(arrive - timedelta(days=11)).isoformat()))
    assert status == 201, created
    assert created["dockage_fee"] == "73.00", created
    assert created["shore_power_fee"] == "16.00", created
    assert created["total"] == "89.00", created
    assert created["balance_after"] == "911.00", created
    status, cancelled = cancel(
        created["id"], (arrive - timedelta(days=10)).isoformat())
    assert status == 200 and cancelled["refund"] == "89.00", cancelled
    print("live cross season pricing ok, dockage=73.00 total=89.00")

    # Adjacent half open stays on both sides, plus GiST exclusion.
    status, first = book(stay_payload(base, base + timedelta(days=2)))
    assert status == 201, first
    check_gist_exclusion(base, base + timedelta(days=2))
    status, after = book(stay_payload(
        base + timedelta(days=2), base + timedelta(days=3)))
    assert status == 201, after
    status, before = book(stay_payload(
        base - timedelta(days=1), base))
    assert status == 201, before
    print("live adjacent half open stays ok")
    for row in (first, after, before):
        status, cancelled = cancel(
            row["id"], (base - timedelta(days=6)).isoformat())
        assert status == 200, cancelled
        assert cancelled["refund"] == row["total"], cancelled

    # Insufficient credit: 402 and no side effects.
    status, body = book(stay_payload(
        base + timedelta(weeks=4), base + timedelta(weeks=4, days=2),
        owner_id=2))
    assert status == 402 and body["code"] == "insufficient_credit", body
    status, owner = get_json("/owners/2")
    assert owner["balance"] == "50.00", owner
    print("live insufficient credit rejected with 402")

    # Concurrent bookings against one fresh balance never overdraw.
    owner_id = fresh_owner(runs, 50000)
    status, catalog = get_json("/slips")
    slip_ids = [
        slip["id"] for slip in catalog["slips"]
        if slip["max_length_m"] >= 9 and slip["max_beam_m"] >= 3
        and slip["max_draft_m"] >= 1.5 and slip["power_amps"] >= 30
    ][:10]
    assert len(slip_ids) == 10, slip_ids
    arrive = datetime(2029 + runs, 7, 10, 12, 0, 0)
    results = []

    def worker(slip_id):
        results.append(book(stay_payload(
            arrive, arrive + timedelta(days=2), owner_id=owner_id,
            slip_id=slip_id, vessel_length_m=9, vessel_beam_m=3,
            vessel_draft_m=1.5, power_amps=30)))

    threads = [threading.Thread(target=worker, args=(sid,))
               for sid in slip_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    statuses = sorted(status for status, _ in results)
    # Each stay totals 91.60; 500.00 covers exactly five.
    assert statuses == [201] * 5 + [402] * 5, statuses
    status, owner = get_json("/owners/" + str(owner_id))
    assert owner["balance"] == "42.00", owner
    print("live concurrent bookings ok, five debits, balance=42.00")

    # Late cancel inside 24 hours keeps 25 percent; repeat is 409.
    late_arrive = datetime(2029 + runs, 7, 17, 12, 0, 0)
    status, created = book(stay_payload(
        late_arrive, late_arrive + timedelta(days=2),
        owner_id=owner_id))
    assert status == 402, created  # 42.00 cannot cover 113.00
    owner_id = fresh_owner(runs + 500000, 50000)
    status, created = book(stay_payload(
        late_arrive, late_arrive + timedelta(days=2),
        owner_id=owner_id))
    assert status == 201, created
    assert created["total"] == "113.00", created
    status, cancelled = cancel(
        created["id"], (late_arrive - timedelta(hours=24)).isoformat())
    assert status == 200, cancelled
    assert cancelled["late_cancel"] is True, cancelled
    assert cancelled["late_cancel_fee"] == "28.25", cancelled
    assert cancelled["refund"] == "84.75", cancelled
    status, body = cancel(
        created["id"], (late_arrive - timedelta(hours=23)).isoformat())
    assert status == 409 and body["code"] == "not_cancellable", body
    print("live late cancel fee ok, repeat cancel rejected with 409")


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
    assert deep["owners"] >= 48, deep
    print("api deep health ok, database=postgresql cache=redis owners=" + str(deep["owners"]))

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
    check_live_contracts(runs)
    print("LIVE CHECK PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("LIVE CHECK FAIL: %s: %s" % (type(exc).__name__, exc))
        sys.exit(1)
