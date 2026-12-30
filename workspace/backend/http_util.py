"""Transport helpers shared by the FastAPI app and the ASGI fallback.

Both transports hand the same normalised request shape to the dispatch
function: a method, a path, a flat query dictionary and a JSON object
body. Keeping that normalisation in one place is what makes the two
transports behave identically in tests and in the Compose stack.
"""
import json
from urllib.parse import parse_qsl

from .errors import ApiError


def parse_query_string(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    pairs = parse_qsl(raw or "", keep_blank_values=True)
    query = {}
    for key, value in pairs:
        query[key] = value
    return query


def parse_json_body(raw, limit_bytes):
    if raw is None or raw == b"" or raw == "":
        return {}
    if isinstance(raw, str):
        raw_bytes = raw.encode("utf-8")
    else:
        raw_bytes = raw
    if len(raw_bytes) > limit_bytes:
        raise ApiError(413, "body_too_large", "request body is too large")
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ApiError(422, "invalid_json", "request body is not valid JSON")
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ApiError(422, "invalid_body", "request body must be a JSON object")
    return parsed


def encode_json(payload):
    return json.dumps(payload, separators=(",", ":"), sort_keys=False).encode(
        "utf-8"
    )


def json_headers(request_id):
    return [
        (b"content-type", b"application/json"),
        (b"x-request-id", request_id.encode("ascii")),
        (b"cache-control", b"no-store"),
    ]


def normalise_path(path):
    if not path:
        return "/"
    if len(path) > 1 and path.endswith("/"):
        return path.rstrip("/")
    return path
