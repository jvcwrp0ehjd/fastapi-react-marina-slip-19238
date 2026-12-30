"""Route table for the HTTP dispatch layer.

Each entry pairs a method and a path pattern with the service method
that handles it. Patterns use named integer segments in braces. The
table is data rather than a chain of conditionals so the FastAPI
registration and the fallback transport read the same source of truth.
"""
import re

ROUTES = [
    ("GET", "/health", "health"),
    ("GET", "/health/deep", "health_deep"),
    ("GET", "/slips", "list_slips"),
    ("GET", "/slips/{slip_id}", "get_slip"),
    ("GET", "/slips/{slip_id}/availability", "availability"),
    ("GET", "/catalog/summary", "catalog_summary"),
    ("GET", "/owners", "list_owners"),
    ("GET", "/owners/{owner_id}", "get_owner"),
    ("GET", "/owners/{owner_id}/statement", "statement"),
    ("POST", "/reservations", "create_reservation"),
    ("GET", "/reservations/{reservation_id}", "get_reservation"),
    ("POST", "/reservations/{reservation_id}/cancel", "cancel_reservation"),
]


def _compile(pattern):
    parts = []
    names = []
    for segment in pattern.strip("/").split("/"):
        if segment.startswith("{") and segment.endswith("}"):
            names.append(segment[1:-1])
            parts.append(r"(\d+)")
        else:
            parts.append(re.escape(segment))
    return re.compile("^/" + "/".join(parts) + "$"), names


_COMPILED = [
    (method, pattern, handler, *_compile(pattern))
    for method, pattern, handler in ROUTES
]


def match(method, path):
    """Return handler name, path parameters and route label, or None."""
    for route_method, pattern, handler, regex, names in _COMPILED:
        if route_method != method:
            continue
        found = regex.match(path)
        if found:
            params = {
                name: int(value) for name, value in zip(names, found.groups())
            }
            return handler, params, method + " " + pattern
    return None


def fastapi_routes():
    return [(pattern, [method]) for method, pattern, _handler in ROUTES]
