"""Deterministic synthetic fixtures for the marina catalog.

Every row is generated from seed 519238. The catalog holds four docks,
24 slips with amenity tags, 48 vessel owners and 180 completed
historical stays from 2025. Owner balances reconcile with the ledger:
each owner starts from an opening credit row and historical stays post
debit rows, so the ledger sum equals the stored balance from the first
boot. The first three slips and owners carry fixed values that the
instruction document names, and the remaining rows come from the
seeded generator in a stable order.
"""
import random
from datetime import date, timedelta

SEED = 519238

DOCKS = [
    ("A", "Dock A, harbor office row", "Closest to the office and fuel dock.", 2),
    ("B", "Dock B, north basin", "Quiet water with a short walk to parking.", 5),
    ("C", "Dock C, south basin", "Wide fairway suited to longer vessels.", 7),
    ("D", "Dock D, outer row", "Deep water at the harbor entrance.", 10),
]

AMENITY_POOL = [
    "water hookup",
    "dock box",
    "shaded seating",
    "bicycle rack",
    "shower access",
    "laundry access",
    "waste pump out",
    "ice machine nearby",
]


def canonical_slips():
    return [
        (1, "A01", "A", 12.0, 4.0, 2.0, 50),
        (2, "A02", "A", 8.0, 3.0, 1.5, 30),
        (3, "A03", "A", 15.0, 5.0, 2.5, 50),
    ]


def generated_slips(rng):
    slips = list(canonical_slips())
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
    return slips


def slip_amenities(slips):
    rows = []
    for slip in slips:
        slip_id = slip[0]
        first = AMENITY_POOL[slip_id % len(AMENITY_POOL)]
        second = AMENITY_POOL[(slip_id * 3 + 1) % len(AMENITY_POOL)]
        rows.append((slip_id, first))
        if second != first:
            rows.append((slip_id, second))
        if slip[6] >= 50:
            rows.append((slip_id, "50A shore power pedestal"))
        elif slip[6] == 30:
            rows.append((slip_id, "30A shore power pedestal"))
    return rows


def owner_balances(rng):
    target_balance = {1: 100000, 2: 5000, 3: 50000}
    for owner_id in range(4, 49):
        target_balance[owner_id] = rng.randrange(20000, 90001, 500)
    return target_balance


def historical_stays(slips):
    stays = []
    per_slip = {}
    for index in range(180):
        slip = slips[index % 24]
        owner_id = (index % 48) + 1
        slot = per_slip.get(slip[0], 0)
        per_slip[slip[0]] = slot + 1
        arrive = date(2025, 1, 6) + timedelta(days=14 * slot)
        depart = arrive + timedelta(days=2)
        total_cents = 6000 + (index % 7) * 750
        stays.append((slip[0], owner_id, arrive, depart, total_cents))
    return stays


def build_fixtures():
    rng = random.Random(SEED)
    slips = generated_slips(rng)
    balances = owner_balances(rng)
    stays = historical_stays(slips)
    return {
        "docks": list(DOCKS),
        "slips": slips,
        "amenities": slip_amenities(slips),
        "balances": balances,
        "stays": stays,
    }
