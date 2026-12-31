"""Behavior only verifier for the marina slip reservation task.

Offline, tests drive the public HTTP dispatch contract against a
fresh seeded SQLite file, plus the real FastAPI app over its ASGI
interface when the pinned dependencies are installed (the standard
library fallback ASGI app otherwise, so nothing is ever skipped).
With REQUIRE_LIVE_INFRA=1 the suite instead runs against the live
Compose stack: API_BASE_URL over the standard library HTTP client,
direct PostgreSQL writes through pg8000 and Redis through redis-py,
with no SQLite fallback and zero skipped tests. No test inspects
source code shape, so any implementation that honors the specified
behavior passes.
"""
import asyncio
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from urllib.parse import urlparse

ROOT = os.environ.get("MARINA_ROOT") or os.path.join(os.path.dirname(__file__), "..")
ROOT = os.path.abspath(ROOT)
sys.path.insert(0, ROOT)

from workspace.backend.main import FallbackASGI, dispatch, make_service  # noqa: E402
from workspace.backend.store import init_db  # noqa: E402

BOOKING = {
    "owner_id": 1,
    "slip_id": 1,
    "vessel_name": "Synthetic Vessel Test",
    "vessel_length_m": 10,
    "vessel_beam_m": 3.5,
    "vessel_draft_m": 1.8,
    "power_amps": 50,
    "arrive_at": "2026-07-10T12:00:00",
    "depart_at": "2026-07-12T12:00:00",
    "now": "2026-07-01T09:00:00",
}


class MarinaBehaviorTest(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(self.db_path)
        init_db(self.db_path)
        self.service = make_service(self.db_path)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db_path + suffix)
            except OSError:
                pass

    def call(self, method, path, query=None, body=None):
        return dispatch(self.service, method, path, query or {}, body or {})

    def book(self, **overrides):
        payload = dict(BOOKING)
        payload.update(overrides)
        return self.call("POST", "/reservations", body=payload)

    # Regression: baseline catalog and seed stay intact.
    def test_health_and_catalog_regression(self):
        status, body = self.call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["slips"], 24)
        status, body = self.call("GET", "/slips")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["slips"]), 24)
        first = body["slips"][0]
        self.assertEqual(first["code"], "A01")
        self.assertEqual(first["max_length_m"], 12.0)
        self.assertEqual(first["power_amps"], 50)
        status, body = self.call("GET", "/owners/1")
        self.assertEqual(status, 200)
        self.assertEqual(body["balance"], "1000.00")

    def test_seeded_history_counts(self):
        conn = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM owners").fetchone()[0], 48)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM reservations WHERE status='completed'"
                ).fetchone()[0],
                180,
            )
        finally:
            conn.close()

    def test_catalog_summary_and_deep_health(self):
        status, body = self.call("GET", "/catalog/summary")
        self.assertEqual(status, 200)
        self.assertEqual(body["slip_count"], 24)
        self.assertEqual(len(body["docks"]), 4)
        self.assertIn("amenity_counts", body)
        status, body = self.call("GET", "/health/deep")
        self.assertEqual(status, 200)
        self.assertEqual(body["database"]["engine"], "sqlite")
        self.assertEqual(body["cache"]["backend"], "memory")
        self.assertTrue(body["cache"]["reachable"])
        status, body = self.call("GET", "/slips/1")
        self.assertEqual(status, 200)
        self.assertEqual(body["code"], "A01")
        self.assertTrue(body["amenities"])
        status, body = self.call("GET", "/owners", {"limit": "3", "offset": "0"})
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], 48)
        self.assertEqual(len(body["items"]), 3)
        self.assertTrue(body["has_more"])

    # Vessel fit gating.
    def test_fit_length_rejected_422(self):
        status, body = self.book(vessel_length_m=12.5)
        self.assertEqual(status, 422)
        self.assertEqual(body["code"], "vessel_does_not_fit")

    def test_fit_beam_and_draft_rejected_422(self):
        for overrides in ({"vessel_beam_m": 4.1}, {"vessel_draft_m": 2.1}):
            status, _ = self.book(**overrides)
            self.assertEqual(status, 422, overrides)

    def test_fit_power_exceeds_slip_422(self):
        status, _ = self.book(slip_id=2, vessel_length_m=7, vessel_beam_m=2.8,
                              vessel_draft_m=1.2, power_amps=50)
        self.assertEqual(status, 422)

    def test_exact_fit_boundary_allowed(self):
        status, body = self.book(vessel_length_m=12, vessel_beam_m=4, vessel_draft_m=2)
        self.assertEqual(status, 201, body)

    def test_invalid_range_and_power_422(self):
        status, _ = self.book(depart_at="2026-07-10T12:00:00")
        self.assertEqual(status, 422)
        status, _ = self.book(power_amps=20)
        self.assertEqual(status, 422)

    def test_unknown_owner_and_slip_404(self):
        self.assertEqual(self.book(owner_id=9999)[0], 404)
        self.assertEqual(self.book(slip_id=9999)[0], 404)
        self.assertEqual(self.call("GET", "/owners/9999")[0], 404)

    # Pricing: peak season, cross season, off season, power tiers.
    def test_peak_pricing_exact(self):
        status, body = self.book()
        self.assertEqual(status, 201, body)
        self.assertEqual(body["nights"], 2)
        self.assertEqual(body["dockage_fee"], "84.00")
        self.assertEqual(body["shore_power_fee"], "29.00")
        self.assertEqual(body["total"], "113.00")
        self.assertEqual(body["balance_after"], "887.00")
        self.assertEqual(body["status"], "confirmed")

    def test_cross_season_pricing_exact(self):
        status, body = self.book(
            arrive_at="2026-05-31T12:00:00", depart_at="2026-06-02T12:00:00",
            power_amps=30, now="2026-05-20T09:00:00",
        )
        self.assertEqual(status, 201, body)
        self.assertEqual(body["dockage_fee"], "73.00")
        self.assertEqual(body["shore_power_fee"], "16.00")
        self.assertEqual(body["total"], "89.00")

    def test_off_season_no_power_pricing(self):
        status, body = self.book(
            arrive_at="2026-01-10T12:00:00", depart_at="2026-01-13T12:00:00",
            power_amps=0, now="2026-01-02T09:00:00",
        )
        self.assertEqual(status, 201, body)
        self.assertEqual(body["total"], "66.00")

    # Overlap guard with half open intervals.
    def test_overlap_rejected_409(self):
        self.assertEqual(self.book()[0], 201)
        for arrive, depart in (
            ("2026-07-11T12:00:00", "2026-07-13T12:00:00"),
            ("2026-07-10T13:00:00", "2026-07-11T12:00:00"),
            ("2026-07-09T12:00:00", "2026-07-13T12:00:00"),
        ):
            status, body = self.book(arrive_at=arrive, depart_at=depart)
            self.assertEqual(status, 409, (arrive, depart, body))

    def test_adjacent_half_open_allowed(self):
        self.assertEqual(self.book()[0], 201)
        status, body = self.book(arrive_at="2026-07-12T12:00:00",
                                 depart_at="2026-07-13T12:00:00")
        self.assertEqual(status, 201, body)
        status, body = self.book(arrive_at="2026-07-09T12:00:00",
                                 depart_at="2026-07-10T12:00:00")
        self.assertEqual(status, 201, body)

    def test_availability_reflects_booking(self):
        self.assertEqual(self.book()[0], 201)
        status, body = self.call(
            "GET", "/slips/1/availability",
            {"arrive_at": "2026-07-11T12:00:00", "depart_at": "2026-07-12T12:00:00"},
        )
        self.assertEqual(status, 200)
        self.assertFalse(body["available"])
        self.assertEqual(len(body["conflicts"]), 1)
        status, body = self.call(
            "GET", "/slips/1/availability",
            {"arrive_at": "2026-07-12T12:00:00", "depart_at": "2026-07-13T12:00:00"},
        )
        self.assertTrue(body["available"])

    # Atomic debit and insufficient funds.
    def test_insufficient_credit_402_no_side_effects(self):
        status, body = self.book(owner_id=2)
        self.assertEqual(status, 402)
        self.assertEqual(body["code"], "insufficient_credit")
        status, owner = self.call("GET", "/owners/2")
        self.assertEqual(owner["balance"], "50.00")
        status, stmt = self.call("GET", "/owners/2/statement", {"month": "2026-07"})
        self.assertEqual(stmt["entries"], [])

    def test_concurrent_debits_never_overdraw(self):
        # Owner 900 can afford exactly three of the 91.60 bookings below.
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO owners (id, display_name, balance_cents, version)"
            " VALUES (900, 'Synthetic Owner Concurrency', 27480, 0)"
        )
        conn.execute(
            "INSERT INTO ledger (owner_id, reservation_id, kind, amount_cents,"
            " balance_after_cents, created_at, memo)"
            " VALUES (900, NULL, 'opening_credit', 27480, 27480,"
            " '2026-06-01T09:00:00', 'synthetic concurrency fixture')"
        )
        slip_ids = [r[0] for r in conn.execute(
            "SELECT id FROM slips WHERE max_length_m >= 9 AND max_beam_m >= 3"
            " AND max_draft_m >= 1.5 AND power_amps >= 30 ORDER BY id LIMIT 10"
        )]
        conn.commit()
        conn.close()
        self.assertEqual(len(slip_ids), 10)
        results = []

        def worker(slip_id):
            service = make_service(self.db_path)
            payload = dict(BOOKING, owner_id=900, slip_id=slip_id,
                           vessel_length_m=9, vessel_beam_m=3, vessel_draft_m=1.5,
                           power_amps=30)
            status, _body = dispatch(service, "POST", "/reservations", {}, payload)
            results.append(status)

        threads = [threading.Thread(target=worker, args=(sid,)) for sid in slip_ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(sorted(results), [201, 201, 201] + [402] * 7, results)
        status, owner = self.call("GET", "/owners/900")
        self.assertEqual(owner["balance_cents"], 0)
        status, stmt = self.call("GET", "/owners/900/statement", {"month": "2026-07"})
        debits = [e for e in stmt["entries"] if e["kind"] == "booking_debit"]
        self.assertEqual(len(debits), 3)
        self.assertTrue(stmt["ledger_matches_balance"])

    # Cancellation and ledger immutability.
    def test_early_cancel_full_refund(self):
        _, created = self.book()
        status, body = self.call(
            "POST", "/reservations/%d/cancel" % created["id"],
            body={"now": "2026-07-08T11:59:00"},
        )
        self.assertEqual(status, 200, body)
        self.assertFalse(body["late_cancel"])
        self.assertEqual(body["refund"], "113.00")
        self.assertEqual(body["late_cancel_fee"], "0.00")
        self.assertEqual(body["balance_after"], "1000.00")
        self.assertEqual(body["status"], "cancelled")
        self.assertEqual(body["total"], "113.00")

    def test_late_cancel_fee_ledger(self):
        _, created = self.book()
        status, body = self.call(
            "POST", "/reservations/%d/cancel" % created["id"],
            body={"now": "2026-07-09T12:00:00"},
        )
        self.assertEqual(status, 200, body)
        self.assertTrue(body["late_cancel"])
        self.assertEqual(body["late_cancel_fee"], "28.25")
        self.assertEqual(body["refund"], "84.75")
        self.assertEqual(body["balance_after"], "971.75")
        status, stmt = self.call("GET", "/owners/1/statement", {"month": "2026-07"})
        kinds = [(e["kind"], e["amount_cents"]) for e in stmt["entries"]]
        self.assertEqual(
            kinds,
            [("booking_debit", -11300), ("cancel_refund", 11300),
             ("late_cancel_fee", -2825)],
        )
        self.assertEqual(stmt["month_total_cents"], -2825)
        self.assertTrue(stmt["ledger_matches_balance"])

    def test_double_cancel_409_and_rebook_after_cancel(self):
        _, created = self.book()
        self.call("POST", "/reservations/%d/cancel" % created["id"],
                  body={"now": "2026-07-01T10:00:00"})
        status, _ = self.call("POST", "/reservations/%d/cancel" % created["id"],
                              body={"now": "2026-07-01T11:00:00"})
        self.assertEqual(status, 409)
        status, body = self.book()
        self.assertEqual(status, 201, body)

    # Statement reconciliation.
    def test_statement_sums_match_ledger(self):
        self.book()
        self.book(slip_id=3, arrive_at="2026-07-20T12:00:00",
                  depart_at="2026-07-21T12:00:00", power_amps=30,
                  now="2026-07-02T09:00:00")
        status, stmt = self.call("GET", "/owners/1/statement", {"month": "2026-07"})
        self.assertEqual(status, 200)
        self.assertEqual(
            sum(e["amount_cents"] for e in stmt["entries"]), stmt["month_total_cents"]
        )
        self.assertEqual(stmt["totals_by_kind_cents"]["booking_debit"],
                         stmt["month_total_cents"])
        self.assertEqual(stmt["balance_cents"], 100000 + stmt["month_total_cents"])
        self.assertTrue(stmt["ledger_matches_balance"])
        status, empty = self.call("GET", "/owners/1/statement", {"month": "2026-08"})
        self.assertEqual(empty["entries"], [])
        self.assertEqual(empty["month_total_cents"], 0)

    def test_get_reservation_roundtrip(self):
        _, created = self.book()
        status, body = self.call("GET", "/reservations/%d" % created["id"])
        self.assertEqual(status, 200)
        self.assertEqual(body["total"], "113.00")
        self.assertEqual(self.call("GET", "/reservations/99999")[0], 404)

    # Transport level checks: fallback ASGI always, FastAPI when installed.
    def test_fallback_asgi_transport(self):
        app = FallbackASGI(self.service)

        async def run():
            sent = []
            body = json.dumps(BOOKING).encode()

            async def receive():
                return {"type": "http.request", "body": body, "more_body": False}

            async def send(message):
                sent.append(message)

            await app(
                {"type": "http", "method": "POST", "path": "/reservations",
                 "query_string": b""},
                receive, send,
            )
            return sent

        sent = asyncio.run(run())
        self.assertEqual(sent[0]["status"], 201)
        payload = json.loads(sent[1]["body"].decode())
        self.assertEqual(payload["total"], "113.00")

    def test_fastapi_transport(self):
        # Drive the real ASGI app directly with the standard library:
        # FastAPI when the pinned dependencies are installed, the
        # fallback ASGI app otherwise. Never skipped, no httpx needed.
        if importlib.util.find_spec("fastapi"):
            os.environ["MARINA_DB"] = self.db_path
            from workspace.backend.main import build_app

            app = build_app(self.db_path)
        else:
            app = FallbackASGI(self.service)

        async def call_asgi(method, path, payload=None):
            body = json.dumps(payload).encode() if payload else b""
            sent = []

            async def receive():
                return {"type": "http.request", "body": body,
                        "more_body": False}

            async def send(message):
                sent.append(message)

            await app(
                {"type": "http", "method": method, "path": path,
                 "query_string": b"", "headers": [
                     (b"content-type", b"application/json"),
                     (b"host", b"testserver"),
                 ]},
                receive, send,
            )
            status = sent[0]["status"]
            data = b"".join(
                m.get("body", b"") for m in sent
                if m["type"] == "http.response.body"
            )
            return status, json.loads(data.decode() or "{}")

        status, body = asyncio.run(
            call_asgi("POST", "/reservations", BOOKING))
        self.assertEqual(status, 201, body)
        self.assertEqual(body["total"], "113.00")
        status, _ = asyncio.run(call_asgi(
            "POST", "/reservations", dict(BOOKING, vessel_length_m=99)))
        self.assertEqual(status, 422)
        status, body = asyncio.run(call_asgi("GET", "/slips"))
        self.assertEqual(len(body["slips"]), 24)


class LiveInfraBehaviorTest(unittest.TestCase):
    """Live Compose contract tests, selected by REQUIRE_LIVE_INFRA=1.

    Every test talks to the api container over HTTP with the standard
    library client and, where the contract is about the stores
    themselves, writes directly to PostgreSQL through pg8000 and to
    Redis through redis-py. Slots and fixture owners are keyed by a
    Redis counter so reruns against a persistent volume stay clean.
    """

    @classmethod
    def setUpClass(cls):
        cls.api = os.environ.get(
            "API_BASE_URL", os.environ.get("API_URL", "http://api:8000")
        ).rstrip("/")
        cls.database_url = os.environ["DATABASE_URL"]
        cls.redis_url = os.environ["REDIS_URL"]
        import redis

        cls.cache = redis.from_url(cls.redis_url, socket_connect_timeout=5)
        cls.runs = int(cls.cache.incr("marina:live-behavior-count"))

    def call(self, method, path, body=None):
        request = urllib.request.Request(
            self.api + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"accept": "application/json",
                     "content-type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(
                    response.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def payload(self, arrive, depart, **overrides):
        body = {
            "owner_id": 1, "slip_id": 1, "vessel_name": "Live Behavior",
            "vessel_length_m": 10, "vessel_beam_m": 3.5,
            "vessel_draft_m": 1.8, "power_amps": 50,
            "arrive_at": arrive.isoformat(),
            "depart_at": depart.isoformat(),
            "now": (arrive - timedelta(days=7)).isoformat(),
        }
        body.update(overrides)
        return body

    def book(self, arrive, depart, **overrides):
        return self.call(
            "POST", "/reservations",
            self.payload(arrive, depart, **overrides))

    def cancel(self, reservation_id, now):
        return self.call(
            "POST", "/reservations/%d/cancel" % reservation_id,
            {"now": now.isoformat()})

    def pg(self):
        import pg8000.dbapi

        parsed = urlparse(self.database_url)
        return pg8000.dbapi.connect(
            user=parsed.username, password=parsed.password,
            host=parsed.hostname, port=parsed.port or 5432,
            database=(parsed.path or "/marina").lstrip("/"))

    def fresh_owner(self, offset, balance_cents):
        owner_id = 920000 + self.runs * 10 + offset
        conn = self.pg()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO owners (id, display_name, balance_cents,"
                " version) VALUES (%s, 'Live Behavior Owner', %s, 0)"
                " ON CONFLICT (id) DO UPDATE SET"
                " balance_cents = EXCLUDED.balance_cents",
                (owner_id, balance_cents))
            cursor.execute(
                "DELETE FROM ledger WHERE owner_id = %s", (owner_id,))
            cursor.execute(
                "INSERT INTO ledger (owner_id, reservation_id, kind,"
                " amount_cents, balance_after_cents, created_at, memo)"
                " VALUES (%s, NULL, 'opening_credit', %s, %s,"
                " '2026-06-01T09:00:00', 'live behavior fixture')",
                (owner_id, balance_cents, balance_cents))
            conn.commit()
        finally:
            conn.close()
        return owner_id

    def test_live_deep_health_engines(self):
        status, body = self.call("GET", "/health/deep")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["database"]["engine"], "postgresql")
        self.assertTrue(body["database"]["reachable"])
        self.assertEqual(body["cache"]["backend"], "redis")
        self.assertTrue(body["cache"]["reachable"])
        self.cache.set("marina:live-behavior-probe", str(self.runs))
        value = self.cache.get("marina:live-behavior-probe")
        if isinstance(value, bytes):
            value = value.decode()
        self.assertEqual(value, str(self.runs))

    def test_live_vessel_fit_422(self):
        arrive = datetime(2040 + self.runs, 7, 10, 12)
        status, body = self.book(
            arrive, arrive + timedelta(days=2), vessel_length_m=12.5)
        self.assertEqual(status, 422, body)
        self.assertEqual(body["code"], "vessel_does_not_fit")
        status, body = self.book(
            arrive, arrive + timedelta(days=2), vessel_beam_m=4.1)
        self.assertEqual(status, 422, body)
        status, body = self.book(
            arrive, arrive + timedelta(days=2), slip_id=2,
            vessel_length_m=7, vessel_beam_m=2.8, vessel_draft_m=1.2)
        self.assertEqual(status, 422, body)

    def test_live_cross_season_pricing_73(self):
        arrive = datetime(2040 + self.runs, 5, 31, 12)
        status, created = self.book(
            arrive, arrive + timedelta(days=2), power_amps=30,
            now=(arrive - timedelta(days=11)).isoformat())
        self.assertEqual(status, 201, created)
        self.assertEqual(created["dockage_fee"], "73.00")
        self.assertEqual(created["shore_power_fee"], "16.00")
        self.assertEqual(created["total"], "89.00")
        self.assertIn("balance_after", created)
        status, cancelled = self.cancel(
            created["id"], arrive - timedelta(days=10))
        self.assertEqual(status, 200, cancelled)
        self.assertEqual(cancelled["refund"], "89.00")

    def test_live_peak_and_off_season_pricing(self):
        arrive = datetime(2040 + self.runs, 8, 24, 12)
        status, created = self.book(arrive, arrive + timedelta(days=2))
        self.assertEqual(status, 201, created)
        self.assertEqual(created["dockage_fee"], "84.00")
        self.assertEqual(created["total"], "113.00")
        self.cancel(created["id"], arrive - timedelta(days=6))
        arrive = datetime(2041 + self.runs, 1, 10, 12)
        status, created = self.book(
            arrive, arrive + timedelta(days=3), power_amps=0)
        self.assertEqual(status, 201, created)
        self.assertEqual(created["total"], "66.00")
        self.cancel(created["id"], arrive - timedelta(days=6))

    def test_live_adjacent_half_open_and_overlap(self):
        base = datetime(2040 + self.runs, 8, 3, 12)
        status, first = self.book(base, base + timedelta(days=2))
        self.assertEqual(status, 201, first)
        status, body = self.book(
            base + timedelta(days=1), base + timedelta(days=3))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["code"], "slip_overlap")
        status, after = self.book(
            base + timedelta(days=2), base + timedelta(days=3))
        self.assertEqual(status, 201, after)
        status, before = self.book(base - timedelta(days=1), base)
        self.assertEqual(status, 201, before)
        for row in (first, after, before):
            status, cancelled = self.cancel(
                row["id"], base - timedelta(days=6))
            self.assertEqual(status, 200, cancelled)
            self.assertEqual(cancelled["refund"], row["total"])

    def test_live_gist_exclusion_constraint(self):
        base = datetime(2040 + self.runs, 8, 10, 12)
        status, first = self.book(base, base + timedelta(days=2))
        self.assertEqual(status, 201, first)
        conn = self.pg()
        try:
            cursor = conn.cursor()
            with self.assertRaises(Exception) as caught:
                cursor.execute(
                    "INSERT INTO reservations (slip_id, owner_id,"
                    " vessel_name, vessel_length_m, vessel_beam_m,"
                    " vessel_draft_m, power_amps, arrive_at, depart_at,"
                    " nights, dockage_cents, power_cents, total_cents,"
                    " status, created_at) VALUES (1, 1, 'Direct', 10,"
                    " 3.5, 1.8, 50, %s, %s, 2, 8400, 2900, 11300,"
                    " 'confirmed', '2026-07-01T09:00:00')",
                    (base.isoformat(),
                     (base + timedelta(days=2)).isoformat()))
                conn.commit()
            self.assertIn("reservations_no_overlap", str(caught.exception))
            conn.rollback()
        finally:
            conn.close()
        self.cancel(first["id"], base - timedelta(days=6))

    def test_live_insufficient_credit_402(self):
        arrive = datetime(2040 + self.runs, 7, 20, 12)
        status, body = self.book(
            arrive, arrive + timedelta(days=2), owner_id=2)
        self.assertEqual(status, 402, body)
        self.assertEqual(body["code"], "insufficient_credit")
        status, owner = self.call("GET", "/owners/2")
        self.assertEqual(owner["balance"], "50.00")

    def test_live_concurrent_debits_never_overdraw(self):
        owner_id = self.fresh_owner(1, 50000)
        status, catalog = self.call("GET", "/slips")
        slip_ids = [
            slip["id"] for slip in catalog["slips"]
            if slip["max_length_m"] >= 9 and slip["max_beam_m"] >= 3
            and slip["max_draft_m"] >= 1.5 and slip["power_amps"] >= 30
        ][:10]
        self.assertEqual(len(slip_ids), 10)
        arrive = datetime(2040 + self.runs, 7, 10, 12)
        results = []

        def worker(slip_id):
            results.append(self.book(
                arrive, arrive + timedelta(days=2), owner_id=owner_id,
                slip_id=slip_id, vessel_length_m=9, vessel_beam_m=3,
                vessel_draft_m=1.5, power_amps=30)[0])

        threads = [threading.Thread(target=worker, args=(sid,))
                   for sid in slip_ids]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        self.assertEqual(sorted(results), [201] * 5 + [402] * 5, results)
        status, owner = self.call("GET", "/owners/%d" % owner_id)
        self.assertEqual(owner["balance"], "42.00")
        status, stmt = self.call(
            "GET", "/owners/%d/statement?month=%s"
            % (owner_id, (arrive - timedelta(days=7)).strftime("%Y-%m")))
        self.assertTrue(stmt["ledger_matches_balance"], stmt)

    def test_live_late_cancel_and_repeat_409(self):
        owner_id = self.fresh_owner(2, 50000)
        arrive = datetime(2040 + self.runs, 7, 17, 12)
        status, created = self.book(
            arrive, arrive + timedelta(days=2), owner_id=owner_id)
        self.assertEqual(status, 201, created)
        self.assertEqual(created["total"], "113.00")
        status, cancelled = self.cancel(
            created["id"], arrive - timedelta(hours=24))
        self.assertEqual(status, 200, cancelled)
        self.assertTrue(cancelled["late_cancel"])
        self.assertEqual(cancelled["late_cancel_fee"], "28.25")
        self.assertEqual(cancelled["refund"], "84.75")
        status, body = self.cancel(
            created["id"], arrive - timedelta(hours=23))
        self.assertEqual(status, 409, body)
        self.assertEqual(body["code"], "not_cancellable")


def load_tests(loader, standard_tests, pattern):
    if os.environ.get("REQUIRE_LIVE_INFRA") == "1":
        return loader.loadTestsFromTestCase(LiveInfraBehaviorTest)
    return loader.loadTestsFromTestCase(MarinaBehaviorTest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
