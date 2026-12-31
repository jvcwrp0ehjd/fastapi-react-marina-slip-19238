"""Row to JSON view conversion for catalog and owner records."""
from datetime import timezone

from .money import format_cents


def _iso_text(value):
    """Render a stored timestamp as naive UTC ISO text.

    PostgreSQL returns timestamptz columns as aware datetimes while
    SQLite returns the stored text; both must reach the API in the
    same shape the client sent.
    """
    if hasattr(value, "isoformat"):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat()
    return value


def slip_view(row, amenities=None):
    view = {
        "id": int(row["id"]),
        "code": row["code"],
        "dock": row["dock"],
        "max_length_m": float(row["max_length_m"]),
        "max_beam_m": float(row["max_beam_m"]),
        "max_draft_m": float(row["max_draft_m"]),
        "power_amps": int(row["power_amps"]),
    }
    if amenities is not None:
        view["amenities"] = list(amenities)
    return view


def dock_view(row):
    return {
        "code": row["code"],
        "display_name": row["display_name"],
        "description": row["description"],
        "walk_minutes": int(row["walk_minutes"]),
    }


def owner_view(row):
    balance_cents = int(row["balance_cents"])
    return {
        "id": int(row["id"]),
        "display_name": row["display_name"],
        "balance": format_cents(balance_cents),
        "balance_cents": balance_cents,
    }


def reservation_view(row):
    return {
        "id": int(row["id"]),
        "slip_id": int(row["slip_id"]),
        "owner_id": int(row["owner_id"]),
        "vessel_name": row["vessel_name"],
        "vessel_length_m": float(row["vessel_length_m"]),
        "vessel_beam_m": float(row["vessel_beam_m"]),
        "vessel_draft_m": float(row["vessel_draft_m"]),
        "power_amps": int(row["power_amps"]),
        "arrive_at": _iso_text(row["arrive_at"]),
        "depart_at": _iso_text(row["depart_at"]),
        "nights": int(row["nights"]),
        "dockage_fee": format_cents(row["dockage_cents"]),
        "shore_power_fee": format_cents(row["power_cents"]),
        "total": format_cents(row["total_cents"]),
        "total_cents": int(row["total_cents"]),
        "status": row["status"],
    }


def ledger_entry_view(row):
    return {
        "id": int(row["id"]),
        "reservation_id": (
            int(row["reservation_id"]) if row["reservation_id"] is not None else None
        ),
        "kind": row["kind"],
        "amount": format_cents(row["amount_cents"]),
        "amount_cents": int(row["amount_cents"]),
        "balance_after": format_cents(row["balance_after_cents"]),
        "created_at": _iso_text(row["created_at"]),
        "memo": row["memo"],
    }
