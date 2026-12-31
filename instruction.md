# Community marina wet slip and shore power reservations

## Context

The workspace contains a working baseline for a community marina: a
FastAPI backend with a seeded slip catalog, dock and amenity data,
harbor credit balances, catalog caching and health reporting, plus a
React 18 slip map with dock and power filters and an owner balance
lookup. Booking does not exist yet. The availability, booking,
cancellation and statement endpoints return HTTP 501, and the UI has
no booking flow.

All data is synthetic and deterministic. The seed (seed=519238) creates
4 docks, 24 slips, 48 vessel owners and 180 completed historical
stays from 2025. Owner 1 starts with 1000.00 harbor credits, owner 2 with 50.00
and owner 3 with 500.00. Slip A01 (id 1) accepts vessels up to 12 m
long, 4 m beam and 2 m draft with 50A shore power. Slip A02 (id 2)
accepts up to 8 m, 3 m and 1.5 m with 30A shore power.

## Your task

Implement the reservation feature set end to end, in the backend and in
the React UI, without breaking the catalog, health or owner endpoints.

### API contract

1. `GET /health` returns `{"status": "ok", "slips": 24}`.
   `GET /health/deep` also reports which database engine and cache
   backend answered.
2. `GET /slips` returns the slip catalog, with optional `dock`,
   `min_power` and `min_length_m` filters. `GET /slips/{id}` returns
   one slip with its amenities, and `GET /catalog/summary` returns
   dock, power and amenity counts.
3. `GET /owners/{id}` returns the owner and current balance. Unknown
   owners return 404. `GET /owners` lists owners with `limit` and
   `offset` pagination.
4. `GET /slips/{id}/availability?arrive_at=...&depart_at=...` returns
   whether the slip is free for that range plus any conflicts.
5. `POST /reservations` books a stay. Body fields: `owner_id`,
   `slip_id`, `vessel_name`, `vessel_length_m`, `vessel_beam_m`,
   `vessel_draft_m`, `power_amps` (0, 30 or 50), `arrive_at`,
   `depart_at`, and optionally `now` (used as the booking timestamp so
   tests stay deterministic). Success returns 201 with the reservation,
   its fee breakdown and `balance_after`.
6. `GET /reservations/{id}` returns one reservation.
7. `POST /reservations/{id}/cancel` cancels a confirmed reservation.
   The body may carry `now`. Success returns the cancelled reservation
   plus `late_cancel`, `late_cancel_fee`, `refund` and `balance_after`.
8. `GET /owners/{id}/statement?month=YYYY-MM` returns the ledger
   entries for that month, totals by kind, the month total, the current
   balance, and whether the all time ledger sum matches the balance.

### Exact interface contracts

These names and shapes are part of the contract. A clean room
implementation that matches only this section must line up with the
verifier exactly.

`POST /reservations` success (201) returns one flat JSON object: the
reservation view fields `id`, `slip_id`, `owner_id`, `vessel_name`,
`vessel_length_m`, `vessel_beam_m`, `vessel_draft_m`, `power_amps`,
`arrive_at`, `depart_at`, `nights`, `dockage_fee`, `shore_power_fee`,
`total`, `total_cents` and `status` (`"confirmed"`), plus
`balance_after`. Money fields `dockage_fee`, `shore_power_fee`,
`total` and `balance_after` are decimal strings with two places, for
example `"73.00"`; `total_cents` is the integer cent amount.
`GET /reservations/{id}` returns the same flat reservation view
without `balance_after`. `POST /reservations/{id}/cancel` success
(200) returns the flat reservation view with `status` `"cancelled"`
plus `late_cancel` (boolean), `late_cancel_fee`, `refund` and
`balance_after` as decimal strings. Availability returns
`{"slip_id", "arrive_at", "depart_at", "available", "conflicts"}`
where `conflicts` is a list of flat reservation views. A statement
returns `owner_id`, `month`, `entries` (each with `id`,
`reservation_id`, `kind`, `amount_cents`, `amount`,
`balance_after`, `created_at`, `memo`), `totals_by_kind_cents`,
`month_total_cents`, `month_total`, `balance_cents`, `balance`,
`all_time_ledger_sum_cents` and `ledger_matches_balance`.

Every error response is `{"detail": <human readable text>, "code":
<machine code>}`. The exact codes are: `vessel_does_not_fit` (422,
vessel dimension or shore power above the slip limits),
`invalid_dimensions` (422, non positive vessel dimension),
`invalid_power` (422, power not 0, 30 or 50), `invalid_range` (422,
departure at or before arrival), `slip_not_found` (404),
`owner_not_found` (404), `reservation_not_found` (404),
`slip_overlap` (409, confirmed stay overlaps on the same slip),
`not_cancellable` (409, reservation is not confirmed, including a
second cancel), and `insufficient_credit` (402, balance below the
booking total, with no side effects).

The pure helpers in `workspace/frontend/src/bookingLogic.js` must
export exactly these functions with these camelCase shapes:

- `estimateFee({ lengthM, powerAmps, arriveAt, departAt })` returns
  `{ nights, dockageCents, powerCents, totalCents }` in integer
  cents, using the same seasonal pricing as the server. Example:
  length 10, 50A, 2026-07-10T12:00:00Z to 2026-07-12T12:00:00Z gives
  nights 2, dockageCents 8400, powerCents 2900, totalCents 11300.
  Cross season example: length 10, 30A, 2026-05-31T12:00:00Z to
  2026-06-02T12:00:00Z gives dockage 73.00 (one shoulder night and
  one peak night) and totalCents 8900.
- `vesselFits(slip, vessel)` where slip carries `max_length_m`,
  `max_beam_m`, `max_draft_m` and `power_amps`, and vessel is
  `{ lengthM, beamM, draftM, powerAmps }`; returns a boolean, with
  exact boundary values allowed.
- `lateCancelFeeCents(totalCents, arriveAt, now)` returns 0 when
  `now` is more than 24 hours before `arriveAt`, otherwise 25
  percent of `totalCents` rounded half up (11300 at exactly 24
  hours before arrival gives 2825).
- `statementTotalCents(entries)` sums `amount_cents` over statement
  entries and returns the integer cent total.
- `formatMoney(cents)` and `formatSignedMoney(cents)` already exist
  in the baseline and must keep working.

### Business rules

1. Vessel fit. Length, beam and draft must each be at or below the slip
   limits, and requested shore power must not exceed the slip supply.
   Violations return 422. Non positive dimensions, a power value other
   than 0, 30 or 50, and `depart_at` at or before `arrive_at` also
   return 422. Unknown slip or owner returns 404.
2. Overlap. Confirmed stays on one slip use half open intervals
   `[arrive_at, depart_at)`. Any overlap returns 409. A stay that starts
   exactly when another departs, or departs exactly when another
   starts, is allowed. Cancelled stays never block.
3. Pricing. Nights are the stay length in 24 hour blocks, rounded up,
   minimum one. Dockage is charged per vessel metre per night by the
   season of each night start: peak (June to August) 4.20, shoulder
   (April, May, September, October) 3.10, off season (November to
   March) 2.20. Shore power costs 8.00 per night for 30A and 14.50 per
   night for 50A. Use exact decimal money math and round half up to
   cents. Example: a 10 m vessel on 50A for two peak nights pays
   dockage 84.00 plus power 29.00, total 113.00.
4. Atomic debit. The total is debited from the owner harbor credit
   balance as part of booking. If the balance cannot cover the total,
   return 402 and change nothing. Concurrent bookings against one
   balance must never overdraw it and never write a debit without a
   reservation, or a reservation without its debit. Each booking writes
   one immutable `booking_debit` ledger row.
5. Cancellation. Only confirmed reservations can be cancelled; anything
   else returns 409. Cancelling at or after 24 hours before arrival is
   a late cancel: a fee of 25 percent of the total (rounded half up)
   is kept. Earlier cancels refund in full. Money moves only through
   new ledger rows: a `cancel_refund` row for the full total and, for
   late cancels, a `late_cancel_fee` row. The original reservation
   amounts never change; only its status becomes `cancelled`.
6. Statements. Monthly statement entries, totals by kind and month
   total must reconcile exactly with the ledger, and the all time
   ledger sum for an owner must equal the stored balance at all times.

### React UI

Extend the slip map so a boater can complete the whole workflow:
select a slip, enter owner, vessel dimensions, shore power and stay
dates, see which slips fit the vessel, see a seasonal fee estimate that
matches the server pricing, book, cancel by reservation id, and load a
monthly statement. API errors such as fit, overlap and insufficient
credit must surface as visible alerts. Pure pricing and fit helpers
live in `workspace/frontend/src/bookingLogic.js` so they can be tested offline
with Node.

## Running

Offline, with only Python 3.12 and Node available:

```bash
bash verifier/run_verifier.sh reference
bash verifier/run_verifier.sh alt
bash verifier/run_verifier.sh nop
```

The verifier copies the baseline workspace to a temp tree, applies the
requested implementation, and runs behavior tests against it. The
offline run is pinned to a SQLite file and an in memory cache so it
stays deterministic. The backend dispatch layer also runs under
FastAPI when the pinned dependencies are installed, and under a
standard library ASGI fallback with the identical contract when they
are not.

Milestone checkpoints under `checkpoints/` run the same behavior
tests in four stages against the workspace as it stands, following
the dependency order in `milestones/DAG.json`.

With Docker:

```bash
docker compose up --build
docker compose --profile verify run --rm verify
```

The Compose stack runs four services on an internal network. The api
service builds the React UI, installs the pinned Python lock file
with the pg8000 PostgreSQL driver and the redis-py cache driver, and
serves the UI and API on port 8000. The db service runs PostgreSQL 16
with `workspace/db/schema.sql` applied, and the api seeds the
synthetic fixtures into PostgreSQL on first boot. The cache service
runs Redis 7.2 and holds the slip catalog cache. The verify service
checks the api, db and cache containers from inside the internal
network, including a deep health response that names the PostgreSQL
engine and the Redis cache backend that answered. The verify run
also writes and reads back real data in both stores: it creates a
probe table in PostgreSQL, inserts a row and counts it through
pg8000, and it sets and reads a probe key in Redis through redis-py.
It continues with the full booking contract against the live api,
PostgreSQL and Redis under `REQUIRE_LIVE_INFRA=1`: vessel fit 422,
peak, shoulder, off season and cross season pricing including the
73.00 dockage case, adjacent half open stays, the PostgreSQL
`reservations_no_overlap` GiST exclusion constraint rejecting a
direct overlapping insert, insufficient credit 402, concurrent
bookings that never overdraw one balance, the 25 percent late
cancel fee inside 24 hours, a repeat cancel returning 409, and a
reconciled statement. The verify service never clears
`DATABASE_URL` or `REDIS_URL` and never falls back to SQLite: the
behavior suite runs in the same live mode against `API_BASE_URL`
with the standard library HTTP client, with zero skipped tests,
followed by the UI logic tests. The starting baseline fails that chain with 501
responses and failing behavior tests, which is how the live check
tells an unfinished tree from a finished one. The api and verify
services bind mount the workspace source, so the code under test is
exactly the tree on disk. The schema carries
a database level exclusion constraint that rejects overlapping
confirmed stays on the same slip. Without `DATABASE_URL` and
`REDIS_URL` the app uses a local SQLite file and an in memory cache,
which is the deterministic offline mode the verifier exercises.

## Acceptance criteria

1. A complete task package: instruction, initial workspace, reference
   solution and verifier are all present.
2. The environment starts independently and reproduces deterministically
   from seed=519238.
3. The verifier covers fit, overlap, pricing, concurrent debit safety,
   late cancel fees, statements, UI logic and catalog regression.
   The Compose verify service proves the api, PostgreSQL and Redis
   containers answer each other on the internal network.
4. Incomplete or cheating implementations fail; a second, structurally
   different correct implementation passes.
5. Provenance and licensing are documented, with an SPDX inventory and
   an explicit AI training, evaluation and modification grant.
