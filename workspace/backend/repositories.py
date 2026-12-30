"""Read side queries for slips, docks and owners.

Write paths for the reservation feature belong to the service layer.
These repositories cover the catalog reads that the baseline already
serves, with optional dock and power filters for the slip map.
"""


class SlipRepository:
    def __init__(self, conn):
        self.conn = conn

    def count(self):
        row = self.conn.execute("SELECT COUNT(*) AS n FROM slips").fetchone()
        return int(row["n"])

    def list_all(self, dock=None, min_power=None):
        clauses = []
        params = []
        if dock:
            clauses.append("dock = ?")
            params.append(dock)
        if min_power is not None:
            clauses.append("power_amps >= ?")
            params.append(int(min_power))
        sql = "SELECT * FROM slips"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id"
        return self.conn.execute(sql, params).fetchall()

    def get(self, slip_id):
        return self.conn.execute(
            "SELECT * FROM slips WHERE id = ?", (slip_id,)
        ).fetchone()

    def amenities_by_slip(self):
        rows = self.conn.execute(
            "SELECT slip_id, amenity FROM slip_amenities"
            " ORDER BY slip_id, amenity"
        ).fetchall()
        grouped = {}
        for row in rows:
            grouped.setdefault(int(row["slip_id"]), []).append(row["amenity"])
        return grouped

    def amenity_rows(self):
        return self.conn.execute(
            "SELECT amenity FROM slip_amenities ORDER BY amenity"
        ).fetchall()

    def amenities_for(self, slip_id):
        rows = self.conn.execute(
            "SELECT amenity FROM slip_amenities WHERE slip_id = ?"
            " ORDER BY amenity",
            (slip_id,),
        ).fetchall()
        return [row["amenity"] for row in rows]


class DockRepository:
    def __init__(self, conn):
        self.conn = conn

    def list_all(self):
        return self.conn.execute(
            "SELECT * FROM docks ORDER BY code"
        ).fetchall()

    def slip_counts(self):
        rows = self.conn.execute(
            "SELECT dock, COUNT(*) AS n FROM slips GROUP BY dock"
        ).fetchall()
        return {row["dock"]: int(row["n"]) for row in rows}


class OwnerRepository:
    def __init__(self, conn):
        self.conn = conn

    def count(self):
        row = self.conn.execute("SELECT COUNT(*) AS n FROM owners").fetchone()
        return int(row["n"])

    def get(self, owner_id):
        return self.conn.execute(
            "SELECT * FROM owners WHERE id = ?", (owner_id,)
        ).fetchone()

    def list_page(self, limit, offset):
        return self.conn.execute(
            "SELECT * FROM owners ORDER BY id LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
