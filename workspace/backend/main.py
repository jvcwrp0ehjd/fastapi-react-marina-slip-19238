"""HTTP entry point.

One dispatch function backs both transports: the FastAPI application
used in the Compose stack and wherever the pinned dependencies are
installed, and a standard library ASGI fallback with identical routes
and status codes so offline runs need only Python 3.12. Set
MARINA_FORCE_FALLBACK=1 to exercise the fallback explicitly.
"""
import os
import time

from .config import load_settings
from .errors import ApiError
from .http_util import (
    encode_json,
    json_headers,
    normalise_path,
    parse_json_body,
    parse_query_string,
)
from .marina_service import MarinaService
from .observability import configure_logging, log_event, new_request_id
from .routing import fastapi_routes, match
from .seed_marina import seed_database

DB_PATH = os.environ.get("MARINA_DB", "marina.db")


def make_service(db_path=None):
    settings = load_settings(db_path)
    seed_database(db_path, settings=settings)
    return MarinaService(db_path, settings=settings)


def _call_handler(service, handler, params, query, body):
    if handler == "health":
        return 200, service.health()
    if handler == "health_deep":
        return 200, service.health_deep()
    if handler == "list_slips":
        return 200, service.list_slips(query)
    if handler == "get_slip":
        return 200, service.get_slip(params["slip_id"])
    if handler == "availability":
        return 200, service.availability(
            params["slip_id"], query.get("arrive_at"), query.get("depart_at")
        )
    if handler == "catalog_summary":
        return 200, service.catalog_summary()
    if handler == "list_owners":
        return 200, service.list_owners(query)
    if handler == "get_owner":
        return 200, service.get_owner(params["owner_id"])
    if handler == "statement":
        return 200, service.statement(params["owner_id"], query.get("month"))
    if handler == "create_reservation":
        return 201, service.create_reservation(body)
    if handler == "get_reservation":
        return 200, service.get_reservation(params["reservation_id"])
    if handler == "cancel_reservation":
        return 200, service.cancel_reservation(
            params["reservation_id"], body
        )
    return 404, {"detail": "route not found", "code": "route_not_found"}


def dispatch(service, method, path, query=None, body=None):
    query = query or {}
    body = body or {}
    path = normalise_path(path)
    started = time.monotonic()
    route_label = method + " " + path
    status = 500
    try:
        found = match(method, path)
        if found is None:
            status = 404
            return status, {
                "detail": "route not found",
                "code": "route_not_found",
            }
        handler, params, route_label = found
        status, payload = _call_handler(service, handler, params, query, body)
        return status, payload
    except ApiError as exc:
        status = exc.status
        return status, exc.payload()
    except Exception as exc:
        status = 500
        return status, {
            "detail": "%s: %s" % (type(exc).__name__, exc),
            "code": "internal_error",
        }
    finally:
        duration_ms = (time.monotonic() - started) * 1000.0
        service.metrics.record(route_label, status, duration_ms)


class FallbackASGI:
    """Minimal ASGI app with the same contract as the FastAPI app."""

    def __init__(self, service):
        self.service = service
        self.logger = configure_logging(service.settings.log_level)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        request_id = new_request_id()
        raw = b""
        while True:
            message = await receive()
            raw += message.get("body", b"")
            if not message.get("more_body"):
                break
        method = scope["method"]
        path = normalise_path(scope["path"])
        try:
            body = parse_json_body(
                raw, self.service.settings.request_body_limit_bytes
            )
            query = parse_query_string(scope.get("query_string", b""))
            if method == "GET" and path == "/":
                status, data, content_type = self._index()
            else:
                status, payload = dispatch(
                    self.service, method, path, query, body
                )
                data = encode_json(payload)
                content_type = b"application/json"
        except ApiError as exc:
            status = exc.status
            data = encode_json(exc.payload())
            content_type = b"application/json"
        headers = json_headers(request_id)
        headers[0] = (b"content-type", content_type)
        log_event(
            self.logger,
            "http_request",
            request_id=request_id,
            method=method,
            path=path,
            status=status,
        )
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": headers,
            }
        )
        await send({"type": "http.response.body", "body": data})

    def _index(self):
        dist = os.path.join(
            os.path.dirname(__file__), "..", "frontend", "dist", "index.html"
        )
        if os.path.isfile(dist):
            with open(dist, "rb") as handle:
                return 200, handle.read(), b"text/html; charset=utf-8"
        payload = {
            "detail": "frontend build not present",
            "code": "frontend_not_built",
        }
        return 404, encode_json(payload), b"application/json"


def build_app(db_path=None):
    service = make_service(db_path)
    logger = configure_logging(service.settings.log_level)
    if service.settings.force_fallback_transport:
        return FallbackASGI(service)
    try:
        from fastapi import FastAPI, Request
        from fastapi.responses import JSONResponse
    except ImportError:
        return FallbackASGI(service)

    app = FastAPI(title="Community Marina Slip Reservations")

    async def handle(request: Request):
        request_id = new_request_id()
        try:
            raw = await request.body() if request.method == "POST" else b""
            body = parse_json_body(
                raw, service.settings.request_body_limit_bytes
            )
            status, payload = dispatch(
                service,
                request.method,
                request.url.path,
                dict(request.query_params),
                body,
            )
        except ApiError as exc:
            status, payload = exc.status, exc.payload()
        log_event(
            logger,
            "http_request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=status,
        )
        return JSONResponse(
            status_code=status,
            content=payload,
            headers={"x-request-id": request_id, "cache-control": "no-store"},
        )

    for route_path, methods in fastapi_routes():
        app.add_api_route(route_path, handle, methods=methods)

    dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
    if os.path.isdir(dist):
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    app.state.service = service
    app.state.is_fastapi = True
    return app


app = build_app()
