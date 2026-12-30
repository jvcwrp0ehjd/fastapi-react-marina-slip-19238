"""Pagination parsing for list endpoints."""

from .errors import invalid


def parse_page(query, settings):
    query = query or {}
    raw_limit = query.get("limit")
    raw_offset = query.get("offset")
    try:
        limit = int(raw_limit) if raw_limit is not None else settings.page_size_default
        offset = int(raw_offset) if raw_offset is not None else 0
    except (TypeError, ValueError):
        raise invalid("invalid_pagination", "limit and offset must be integers")
    if limit < 1:
        raise invalid("invalid_pagination", "limit must be at least 1")
    if offset < 0:
        raise invalid("invalid_pagination", "offset must not be negative")
    limit = min(limit, settings.page_size_maximum)
    return limit, offset


def page_payload(items, total, limit, offset):
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }
