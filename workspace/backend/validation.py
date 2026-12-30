"""Small field validators for query strings and JSON bodies.

Validators raise ApiError with a 422 status so the transport layer can
turn them into the same error payload shape everywhere.
"""
import math

from .errors import invalid


def require_mapping(payload):
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise invalid("invalid_body", "request body must be a JSON object")
    return payload


def int_field(payload, field, required=True, default=None):
    value = payload.get(field, default)
    if value is None:
        if required:
            raise invalid("invalid_field", field + " is required")
        return None
    if isinstance(value, bool):
        raise invalid("invalid_field", field + " must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise invalid("invalid_field", field + " must be an integer")
    if isinstance(value, float) and value != number:
        raise invalid("invalid_field", field + " must be an integer")
    return number


def float_field(payload, field, required=True, default=None):
    value = payload.get(field, default)
    if value is None:
        if required:
            raise invalid("invalid_field", field + " is required")
        return None
    if isinstance(value, bool):
        raise invalid("invalid_field", field + " must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise invalid("invalid_field", field + " must be a number")
    if not math.isfinite(number):
        raise invalid("invalid_field", field + " must be a finite number")
    return number


def text_field(payload, field, required=False, default="", max_length=120):
    value = payload.get(field, default)
    if value is None:
        value = default
    text = str(value).strip()
    if required and not text:
        raise invalid("invalid_field", field + " is required")
    if len(text) > max_length:
        raise invalid(
            "invalid_field", field + " must be at most %d characters" % max_length
        )
    return text


def positive_id(value, field):
    number = int_field({field: value}, field)
    if number <= 0:
        raise invalid("invalid_field", field + " must be positive")
    return number
