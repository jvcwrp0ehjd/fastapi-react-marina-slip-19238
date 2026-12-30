"""Behavior only verifier for the marina slip reservation task.

Tests drive the public HTTP dispatch contract (and, when the pinned
dependencies are installed, the real FastAPI app through TestClient).
No test inspects source code shape, so any implementation that honors
the specified behavior passes.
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

    @unittest.skipUnless(
        importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
        "fastapi test client dependencies not installed",
    )
    def test_fastapi_transport(self):
        os.environ["MARINA_DB"] = self.db_path
        from fastapi.testclient import TestClient

        from workspace.backend.main import build_app

        client = TestClient(build_app(self.db_path))
        response = client.post("/reservations", json=BOOKING)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["total"], "113.00")
        response = client.post("/reservations", json=dict(BOOKING, vessel_length_m=99))
        self.assertEqual(response.status_code, 422)
        response = client.get("/slips")
        self.assertEqual(len(response.json()["slips"]), 24)


if __name__ == "__main__":
    unittest.main(verbosity=2)
