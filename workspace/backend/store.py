"""Storage layer for the marina slip reservation task.

Offline deterministic mode uses SQLite from the Python standard library.
When DATABASE_URL points at PostgreSQL, the pg8000 driver (BSD-3-Clause)
is used through the same small wrapper so the service code and its SQL
stay identical. Money is stored as integer cents everywhere; Decimal is
only used at the pricing boundary.
"""
import os
import random
import sqlite3
from datetime import date, timedelta
from urllib.parse import urlparse

SEED = 519238

SQLITE_DDL = [
    """CREATE TABLE IF NOT EXISTS slips (
        id INTEGER PRIMARY KEY,
        code TEXT UNIQUE NOT NULL,
        dock TEXT NOT NULL,
        max_length_m REAL NOT NULL,
        max_beam_m REAL NOT NULL,
        max_draft_m REAL NOT NULL,
        power_amps INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS owners (
        id INTEGER PRIMARY KEY,
        display_name TEXT NOT NULL,
        balance_cents INTEGER NOT NULL,
        version INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS reservations (
        id INTEGER PRIMARY KEY,
        slip_id INTEGER NOT NULL REFERENCES slips(id),
        owner_id INTEGER NOT NULL REFERENCES owners(id),
        vessel_name TEXT NOT NULL,
        vessel_length_m REAL NOT NULL,
        vessel_beam_m REAL NOT NULL,
        vessel_draft_m REAL NOT NULL,
        power_amps INTEGER NOT NULL,
        arrive_at TEXT NOT NULL,
        depart_at TEXT NOT NULL,
        nights INTEGER NOT NULL,
        dockage_cents INTEGER NOT NULL,
        power_cents INTEGER NOT NULL,
        total_cents INTEGER NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS ledger (
        id INTEGER PRIMARY KEY,
        owner_id INTEGER NOT NULL REFERENCES owners(id),
        reservation_id INTEGER REFERENCES reservations(id),
        kind TEXT NOT NULL,
        amount_cents INTEGER NOT NULL,
        balance_after_cents INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        memo TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_res_slip_time ON reservations(slip_id, arrive_at, depart_at)",
    "CREATE INDEX IF NOT EXISTS idx_ledger_owner_time ON ledger(owner_id, created_at)",
]


class Cursor:
    def __init__(self, rows, rowcount, lastrowid):
        self._rows = rows
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class Conn:
    """Thin DB-API wrapper normalising SQLite and PostgreSQL access."""

    def __init__(self, db_path=None):
        self.url = os.environ.get("DATABASE_URL", "")
        self.is_pg = self.url.startswith(("postgres://", "postgresql://"))
        if self.is_pg:
            import pg8000.dbapi  # BSD-3-Clause, only needed in Compose mode

            parsed = urlparse(self.url)
            self.raw = pg8000.dbapi.connect(
                user=parsed.username,
                password=parsed.password,
                host=parsed.hostname,
                port=parsed.port or 5432,
                database=parsed.path.lstrip("/"),
            )
        else:
            path = db_path or os.environ.get("MARINA_DB", "marina.db")
            self.raw = sqlite3.connect(path, timeout=10.0, isolation_level=None)
            self.raw.row_factory = sqlite3.Row
            self.raw.execute("PRAGMA journal_mode=WAL")
            self.raw.execute("PRAGMA busy_timeout=10000")
            self.raw.execute("PRAGMA foreign_keys=ON")

    def execute(self, sql, params=()):
        if self.is_pg:
            cur = self.raw.cursor()
            cur.execute(sql.replace("?", "%s"), tuple(params))
            rows = []
            if cur.description:
                cols = [d[0] for d in cur.description]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()]
            return Cursor(rows, cur.rowcount, None)
        cur = self.raw.execute(sql, tuple(params))
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        return Cursor(rows, cur.rowcount, cur.lastrowid)

    def insert_id(self, sql, params=()):
        if self.is_pg:
            cur = self.execute(sql + " RETURNING id", params)
            return cur.fetchone()["id"]
        return self.execute(sql, params).lastrowid

    def begin_write(self):
        """Start a write transaction that serialises booking writers."""
        if self.is_pg:
            self.execute("BEGIN")
            self.execute("SELECT pg_advisory_xact_lock(519238)")
        else:
            self.execute("BEGIN IMMEDIATE")

    def begin_deferred(self):
        if self.is_pg:
            self.execute("BEGIN")
        else:
            self.execute("BEGIN")

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


def _canonical_slips():
    return [
        (1, "A01", "A", 12.0, 4.0, 2.0, 50),
        (2, "A02", "A", 8.0, 3.0, 1.5, 30),
        (3, "A03", "A", 15.0, 5.0, 2.5, 50),
    ]


def _seed_rows():
    rng = random.Random(SEED)
    slips = list(_canonical_slips())
    for slip_id in range(4, 25):
        dock = "BCD"[(slip_id - 4) // 7]
        slips.append(
            (
                slip_id,
                "%s%02d" % (dock, slip_id - 3),
                dock,
                rng.choice([9.0, 10.0, 12.0, 14.0, 16.0, 18.0]),
                rng.choice([3.2, 3.8, 4.5, 5.0]),
                rng.choice([1.6, 2.0, 2.5, 3.0]),
                rng.choice([30, 50, 50]),
            )
        )
    target_balance = {1: 100000, 2: 5000, 3: 50000}
    for owner_id in range(4, 49):
        target_balance[owner_id] = rng.randrange(20000, 90001, 500)
    # 180 completed historical stays in 2025, spaced per slip so no two
    # stays on the same slip overlap.
    stays = []
    per_slip = {}
    for i in range(180):
        slip = slips[i % 24]
        owner_id = (i % 48) + 1
        k = per_slip.get(slip[0], 0)
        per_slip[slip[0]] = k + 1
        arrive = date(2025, 1, 6) + timedelta(days=14 * k)
        depart = arrive + timedelta(days=2)
        total_cents = 6000 + (i % 7) * 750
        stays.append((slip[0], owner_id, arrive, depart, total_cents))
    return slips, target_balance, stays


def init_db(db_path=None):
    conn = Conn(db_path)
    try:
        if conn.is_pg:
            schema_path = os.path.join(
                os.path.dirname(__file__), "..", "db", "schema.sql"
            )
            with open(schema_path, encoding="utf-8") as fh:
                for stmt in fh.read().split(";"):
                    if stmt.strip():
                        conn.execute(stmt)
        else:
            for stmt in SQLITE_DDL:
                conn.execute(stmt)
        existing = conn.execute("SELECT COUNT(*) AS n FROM slips").fetchone()["n"]
        if existing:
            conn.commit()
            return {"slips": existing, "seeded": False}
        slips, target_balance, stays = _seed_rows()
        conn.begin_write()
        for slip in slips:
            conn.execute(
                "INSERT INTO slips (id, code, dock, max_length_m, max_beam_m,"
                " max_draft_m, power_amps) VALUES (?, ?, ?, ?, ?, ?, ?)",
                slip,
            )
        debits_by_owner = {}
        for _, owner_id, _, _, total in stays:
            debits_by_owner[owner_id] = debits_by_owner.get(owner_id, 0) + total
        running = {}
        for owner_id in range(1, 49):
            opening = target_balance[owner_id] + debits_by_owner.get(owner_id, 0)
            running[owner_id] = opening
            conn.execute(
                "INSERT INTO owners (id, display_name, balance_cents, version)"
                " VALUES (?, ?, ?, 0)",
                (owner_id, "Synthetic Owner %02d" % owner_id, target_balance[owner_id]),
            )
            conn.execute(
                "INSERT INTO ledger (owner_id, reservation_id, kind, amount_cents,"
                " balance_after_cents, created_at, memo)"
                " VALUES (?, NULL, 'opening_credit', ?, ?, '2025-01-01T09:00:00',"
                " 'synthetic opening harbor credit')",
                (owner_id, opening, opening),
            )
        for idx, (slip_id, owner_id, arrive, depart, total) in enumerate(stays):
            arrive_at = arrive.isoformat() + "T12:00:00"
            depart_at = depart.isoformat() + "T12:00:00"
            res_id = conn.insert_id(
                "INSERT INTO reservations (slip_id, owner_id, vessel_name,"
                " vessel_length_m, vessel_beam_m, vessel_draft_m, power_amps,"
                " arrive_at, depart_at, nights, dockage_cents, power_cents,"
                " total_cents, status, created_at)"
                " VALUES (?, ?, ?, 9.0, 3.0, 1.5, 30, ?, ?, 2, ?, ?, ?,"
                " 'completed', ?)",
                (
                    slip_id,
                    owner_id,
                    "Synthetic Vessel %03d" % (idx + 1),
                    arrive_at,
                    depart_at,
                    total - 1600,
                    1600,
                    total,
                    arrive_at,
                ),
            )
            running[owner_id] -= total
            conn.execute(
                "INSERT INTO ledger (owner_id, reservation_id, kind, amount_cents,"
                " balance_after_cents, created_at, memo)"
                " VALUES (?, ?, 'booking_debit', ?, ?, ?, 'synthetic historical stay')",
                (owner_id, res_id, -total, running[owner_id], arrive_at),
            )
        conn.commit()
        return {"slips": len(slips), "owners": 48, "historical_stays": len(stays), "seeded": True}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
