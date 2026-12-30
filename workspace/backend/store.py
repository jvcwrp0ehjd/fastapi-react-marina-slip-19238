"""Storage layer for the marina service.

Two engines share one small wrapper. Offline and test runs use SQLite
from the Python standard library against a local file. The Compose
stack sets DATABASE_URL and the pg8000 driver talks to the PostgreSQL
container. Service code writes one SQL dialect subset with question
mark placeholders; the wrapper translates placeholders for PostgreSQL
and normalises rows to dictionaries on both engines. Money is integer
cents in storage on both engines.
"""
import sqlite3
from urllib.parse import unquote, urlparse

from .config import load_settings
from .schema_loader import postgres_statements, sqlite_statements
from .seed_data import SEED, build_fixtures

__all__ = ["Conn", "Cursor", "init_db", "SEED"]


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

    def __init__(self, db_path=None, settings=None):
        self.settings = settings or load_settings(db_path)
        self.is_pg = self.settings.uses_postgres
        if self.is_pg:
            import pg8000.dbapi

            parsed = urlparse(self.settings.database_url)
            self.raw = pg8000.dbapi.connect(
                user=unquote(parsed.username or ""),
                password=unquote(parsed.password or ""),
                host=parsed.hostname or "localhost",
                port=parsed.port or 5432,
                database=parsed.path.lstrip("/"),
            )
        else:
            path = db_path or self.settings.sqlite_path
            self.raw = sqlite3.connect(path, timeout=10.0, isolation_level=None)
            self.raw.row_factory = sqlite3.Row
            self.raw.execute("PRAGMA journal_mode=WAL")
            self.raw.execute("PRAGMA busy_timeout=10000")
            self.raw.execute("PRAGMA foreign_keys=ON")

    def execute(self, sql, params=()):
        if self.is_pg:
            cursor = self.raw.cursor()
            cursor.execute(sql.replace("?", "%s"), tuple(params))
            rows = []
            if cursor.description:
                columns = [item[0] for item in cursor.description]
                rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            result = Cursor(rows, cursor.rowcount, None)
            cursor.close()
            return result
        cursor = self.raw.execute(sql, tuple(params))
        rows = [dict(row) for row in cursor.fetchall()] if cursor.description else []
        return Cursor(rows, cursor.rowcount, cursor.lastrowid)

    def insert_id(self, sql, params=()):
        if self.is_pg:
            result = self.execute(sql + " RETURNING id", params)
            return int(result.fetchone()["id"])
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
        try:
            self.raw.rollback()
        except Exception:
            pass

    def close(self):
        try:
            self.raw.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rollback()
        self.close()
        return False


def _apply_schema(conn):
    statements = postgres_statements() if conn.is_pg else sqlite_statements()
    for statement in statements:
        conn.execute(statement)


def _count(conn, table):
    row = conn.execute("SELECT COUNT(*) AS n FROM " + table).fetchone()
    return int(row["n"])


def _seed_catalog(conn, fixtures):
    for dock in fixtures["docks"]:
        conn.execute(
            "INSERT INTO docks (code, display_name, description, walk_minutes)"
            " VALUES (?, ?, ?, ?)",
            dock,
        )
    for slip in fixtures["slips"]:
        conn.execute(
            "INSERT INTO slips (id, code, dock, max_length_m, max_beam_m,"
            " max_draft_m, power_amps) VALUES (?, ?, ?, ?, ?, ?, ?)",
            slip,
        )
    for amenity in fixtures["amenities"]:
        conn.execute(
            "INSERT INTO slip_amenities (slip_id, amenity) VALUES (?, ?)",
            amenity,
        )


def _backfill_catalog(conn, fixtures):
    if _count(conn, "docks") == 0:
        for dock in fixtures["docks"]:
            conn.execute(
                "INSERT INTO docks (code, display_name, description,"
                " walk_minutes) VALUES (?, ?, ?, ?)",
                dock,
            )
    if _count(conn, "slip_amenities") == 0:
        for amenity in fixtures["amenities"]:
            conn.execute(
                "INSERT INTO slip_amenities (slip_id, amenity) VALUES (?, ?)",
                amenity,
            )


def init_db(db_path=None, settings=None):
    """Create tables if needed and seed the synthetic fixtures once."""
    conn = Conn(db_path, settings=settings)
    try:
        _apply_schema(conn)
        fixtures = build_fixtures()
        existing = _count(conn, "slips")
        if existing:
            _backfill_catalog(conn, fixtures)
            conn.commit()
            return {
                "slips": existing,
                "owners": _count(conn, "owners"),
                "docks": _count(conn, "docks"),
                "seeded": False,
            }
        slips = fixtures["slips"]
        balances = fixtures["balances"]
        stays = fixtures["stays"]
        conn.begin_write()
        _seed_catalog(conn, fixtures)
        debits_by_owner = {}
        for _slip_id, owner_id, _arrive, _depart, total in stays:
            debits_by_owner[owner_id] = debits_by_owner.get(owner_id, 0) + total
        running = {}
        for owner_id in range(1, 49):
            opening = balances[owner_id] + debits_by_owner.get(owner_id, 0)
            running[owner_id] = opening
            conn.execute(
                "INSERT INTO owners (id, display_name, balance_cents, version)"
                " VALUES (?, ?, ?, 0)",
                (
                    owner_id,
                    "Synthetic Owner %02d" % owner_id,
                    balances[owner_id],
                ),
            )
            conn.execute(
                "INSERT INTO ledger (owner_id, reservation_id, kind,"
                " amount_cents, balance_after_cents, created_at, memo)"
                " VALUES (?, NULL, 'opening_credit', ?, ?,"
                " '2025-01-01T09:00:00', 'synthetic opening harbor credit')",
                (owner_id, opening, opening),
            )
        for index, (slip_id, owner_id, arrive, depart, total) in enumerate(stays):
            arrive_at = arrive.isoformat() + "T12:00:00"
            depart_at = depart.isoformat() + "T12:00:00"
            reservation_id = conn.insert_id(
                "INSERT INTO reservations (slip_id, owner_id, vessel_name,"
                " vessel_length_m, vessel_beam_m, vessel_draft_m, power_amps,"
                " arrive_at, depart_at, nights, dockage_cents, power_cents,"
                " total_cents, status, created_at)"
                " VALUES (?, ?, ?, 9.0, 3.0, 1.5, 30, ?, ?, 2, ?, ?, ?,"
                " 'completed', ?)",
                (
                    slip_id,
                    owner_id,
                    "Synthetic Vessel %03d" % (index + 1),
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
                "INSERT INTO ledger (owner_id, reservation_id, kind,"
                " amount_cents, balance_after_cents, created_at, memo)"
                " VALUES (?, ?, 'booking_debit', ?, ?, ?,"
                " 'synthetic historical stay')",
                (owner_id, reservation_id, -total, running[owner_id], arrive_at),
            )
        conn.commit()
        return {
            "slips": len(slips),
            "owners": 48,
            "docks": len(fixtures["docks"]),
            "historical_stays": len(stays),
            "seeded": True,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
