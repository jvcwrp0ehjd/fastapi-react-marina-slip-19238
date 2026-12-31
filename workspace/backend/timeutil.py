"""Date and time parsing helpers for ISO 8601 values.

API timestamps are naive UTC ISO strings. Inputs may carry a Z
suffix or an explicit offset; both are normalised to naive UTC.
PostgreSQL timestamptz columns come back as aware datetimes and are
normalised the same way, so storage comparisons stay chronological
in both database modes.
"""
from datetime import datetime, timedelta, timezone

from .errors import invalid


def parse_datetime(value, field):
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if not value or not isinstance(value, str):
        raise invalid(
            "invalid_datetime", field + " is required as an ISO datetime"
        )
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise invalid(
            "invalid_datetime", field + " is not a valid ISO datetime"
        )
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def format_datetime(value):
    return value.replace(microsecond=0).isoformat()


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def parse_month(value):
    if not value or len(value) != 7 or value[4] != "-":
        raise invalid("invalid_month", "month must look like YYYY-MM")
    try:
        year = int(value[0:4])
        month = int(value[5:7])
        start = datetime(year, month, 1)
    except ValueError:
        raise invalid("invalid_month", "month must look like YYYY-MM")
    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)
    return value, start, end


def add_days(value, days):
    return value + timedelta(days=days)


def whole_days_between(start, end):
    return (end - start).days
