-- PostgreSQL 16 schema for the marina slip reservation stack.
-- This file is the single schema definition. The offline SQLite mode
-- derives its tables from the same text. btree_gist ships with
-- PostgreSQL under the PostgreSQL License.
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS docks (
    code TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT NOT NULL,
    walk_minutes INTEGER NOT NULL CHECK (walk_minutes >= 0)
);

CREATE TABLE IF NOT EXISTS slips (
    id INTEGER PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    dock TEXT NOT NULL REFERENCES docks(code),
    max_length_m DOUBLE PRECISION NOT NULL CHECK (max_length_m > 0),
    max_beam_m DOUBLE PRECISION NOT NULL CHECK (max_beam_m > 0),
    max_draft_m DOUBLE PRECISION NOT NULL CHECK (max_draft_m > 0),
    power_amps INTEGER NOT NULL CHECK (power_amps IN (0, 30, 50))
);

CREATE TABLE IF NOT EXISTS slip_amenities (
    slip_id INTEGER NOT NULL REFERENCES slips(id),
    amenity TEXT NOT NULL,
    PRIMARY KEY (slip_id, amenity)
);

CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY,
    display_name TEXT NOT NULL,
    balance_cents INTEGER NOT NULL CHECK (balance_cents >= 0),
    version INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reservations (
    id SERIAL PRIMARY KEY,
    slip_id INTEGER NOT NULL REFERENCES slips(id),
    owner_id INTEGER NOT NULL REFERENCES owners(id),
    vessel_name TEXT NOT NULL,
    vessel_length_m DOUBLE PRECISION NOT NULL,
    vessel_beam_m DOUBLE PRECISION NOT NULL,
    vessel_draft_m DOUBLE PRECISION NOT NULL,
    power_amps INTEGER NOT NULL,
    arrive_at TEXT NOT NULL,
    depart_at TEXT NOT NULL,
    nights INTEGER NOT NULL,
    dockage_cents INTEGER NOT NULL,
    power_cents INTEGER NOT NULL,
    total_cents INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (depart_at > arrive_at)
);

CREATE TABLE IF NOT EXISTS ledger (
    id SERIAL PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES owners(id),
    reservation_id INTEGER REFERENCES reservations(id),
    kind TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    balance_after_cents INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    memo TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_slips_dock ON slips(dock, id);
CREATE INDEX IF NOT EXISTS idx_amenities_slip ON slip_amenities(slip_id);
CREATE INDEX IF NOT EXISTS idx_res_slip_time
    ON reservations(slip_id, arrive_at, depart_at);
CREATE INDEX IF NOT EXISTS idx_res_owner_time
    ON reservations(owner_id, arrive_at);
CREATE INDEX IF NOT EXISTS idx_ledger_owner_time
    ON ledger(owner_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_reservation
    ON ledger(reservation_id, id);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'reservations_no_overlap'
    ) THEN
        ALTER TABLE reservations ADD CONSTRAINT reservations_no_overlap
            EXCLUDE USING gist (
                slip_id WITH =,
                tsrange(arrive_at::timestamp, depart_at::timestamp, '[)') WITH &&
            ) WHERE (status = 'confirmed');
    END IF;
END $$;
