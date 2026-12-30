"""Money helpers.

Balances and ledger rows are integer cents in storage. Decimal values
appear only at the presentation boundary so binary floating point never
touches a stored amount.
"""
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def format_cents(cents):
    value = (Decimal(int(cents)) / Decimal(100)).quantize(CENT)
    return format(value, "f")


def decimal_to_cents(amount):
    return int(Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP) * 100)


def parse_cents(text):
    if text is None:
        raise ValueError("amount is required")
    cleaned = str(text).strip().replace(",", "")
    if not cleaned:
        raise ValueError("amount is required")
    return decimal_to_cents(Decimal(cleaned))


def sum_cents(values):
    total = 0
    for value in values:
        total += int(value)
    return total
