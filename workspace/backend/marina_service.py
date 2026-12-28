"""Baseline marina service: catalog reads only.

The booking feature set (vessel fit, overlap guard, seasonal pricing,
atomic harbor credit debit, late cancel ledger, statements) is the task
to implement. Those entry points currently return HTTP 501.
"""
from decimal import Decimal

from .errors import ApiError
from .store import Conn


def money(cents):
    return str((Decimal(cents) / Decimal(100)).quantize(Decimal("0.01")))


def slip_view(row):
    return {
        "id": row["id"],
        "code": row["code"],
        "dock": row["dock"],
        "max_length_m": row["max_length_m"],
        "max_beam_m": row["max_beam_m"],
        "max_draft_m": row["max_draft_m"],
        "power_amps": row["power_amps"],
    }


def owner_view(row):
    return {
        "id": row["id"],
        "display_name": row["display_name"],
        "balance": money(row["balance_cents"]),
        "balance_cents": row["balance_cents"],
    }


class MarinaService:
    def __init__(self, db_path=None):
        self.db_path = db_path

    def _conn(self):
        return Conn(self.db_path)

    def health(self):
        conn = self._conn()
        try:
            n = conn.execute("SELECT COUNT(*) AS n FROM slips").fetchone()["n"]
            return {"status": "ok", "slips": n}
        finally:
            conn.close()

    def list_slips(self):
        conn = self._conn()
        try:
            rows = conn.execute("SELECT * FROM slips ORDER BY id").fetchall()
            return {"slips": [slip_view(r) for r in rows]}
        finally:
            conn.close()

    def get_owner(self, owner_id):
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM owners WHERE id = ?", (owner_id,)
            ).fetchone()
            if row is None:
                raise ApiError(404, "owner_not_found", "owner not found")
            return owner_view(row)
        finally:
            conn.close()

    def _not_built(self):
        raise ApiError(501, "feature_not_implemented", "booking feature not implemented yet")

    def availability(self, slip_id, arrive_at, depart_at):
        self._not_built()

    def create_reservation(self, payload):
        self._not_built()

    def get_reservation(self, reservation_id):
        self._not_built()

    def cancel_reservation(self, reservation_id, payload):
        self._not_built()

    def statement(self, owner_id, month):
        self._not_built()
