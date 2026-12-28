"""HTTP entry point.

One dispatch function backs both transports: the FastAPI application used
in Docker and in any environment with the pinned dependencies installed,
and a standard library ASGI fallback with identical routes and status
codes so the verifier can run offline with only Python 3.12 present.
Set MARINA_FORCE_FALLBACK=1 to exercise the fallback explicitly.
"""
import json
import os
import re

from .errors import ApiError
from .marina_service import MarinaService
from .store import init_db

DB_PATH = os.environ.get("MARINA_DB", "marina.db")


def make_service(db_path=None):
    path = db_path or DB_PATH
    if not os.environ.get("DATABASE_URL"):
        init_db(path)
    return MarinaService(path)


def dispatch(service, method, path, query=None, body=None):
    query = query or {}
    body = body or {}
    try:
        if method == "GET" and path == "/health":
            return 200, service.health()
        if method == "GET" and path == "/slips":
            return 200, service.list_slips()
        m = re.fullmatch(r"/slips/(\d+)/availability", path)
        if method == "GET" and m:
            return 200, service.availability(
                int(m.group(1)), query.get("arrive_at"), query.get("depart_at")
            )
        m = re.fullmatch(r"/owners/(\d+)", path)
        if method == "GET" and m:
            return 200, service.get_owner(int(m.group(1)))
        m = re.fullmatch(r"/owners/(\d+)/statement", path)
        if method == "GET" and m:
            return 200, service.statement(int(m.group(1)), query.get("month"))
        if method == "POST" and path == "/reservations":
            return 201, service.create_reservation(body)
        m = re.fullmatch(r"/reservations/(\d+)", path)
        if method == "GET" and m:
            return 200, service.get_reservation(int(m.group(1)))
        m = re.fullmatch(r"/reservations/(\d+)/cancel", path)
        if method == "POST" and m:
            return 200, service.cancel_reservation(int(m.group(1)), body)
        return 404, {"detail": "route not found", "code": "route_not_found"}
    except ApiError as exc:
        return exc.status, {"detail": exc.detail, "code": exc.code}
    except Exception as exc:  # pragma: no cover, surfaced as 500 for diagnosis
        return 500, {"detail": "%s: %s" % (type(exc).__name__, exc), "code": "internal_error"}


class FallbackASGI:
    """Minimal ASGI app with the same contract as the FastAPI app."""

    def __init__(self, service):
        self.service = service

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        raw = b""
        while True:
            message = await receive()
            raw += message.get("body", b"")
            if not message.get("more_body"):
                break
        body = json.loads(raw.decode("utf-8")) if raw else {}
        from urllib.parse import parse_qsl

        query = dict(parse_qsl(scope.get("query_string", b"").decode("utf-8")))
        status, payload = dispatch(
            self.service, scope["method"], scope["path"], query, body
        )
        data = json.dumps(payload).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": data})


def build_app(db_path=None):
    service = make_service(db_path)
    if os.environ.get("MARINA_FORCE_FALLBACK") == "1":
        return FallbackASGI(service)
    try:
        from fastapi import FastAPI, Request
        from fastapi.responses import JSONResponse
    except ImportError:
        return FallbackASGI(service)

    app = FastAPI(title="Community Marina Slip Reservations")

    async def handle(request: Request):
        body = {}
        if request.method == "POST":
            try:
                body = await request.json()
            except Exception:
                body = {}
        status, payload = dispatch(
            service,
            request.method,
            request.url.path,
            dict(request.query_params),
            body,
        )
        return JSONResponse(status_code=status, content=payload)

    for route_path, methods in [
        ("/health", ["GET"]),
        ("/slips", ["GET"]),
        ("/slips/{slip_id}/availability", ["GET"]),
        ("/owners/{owner_id}", ["GET"]),
        ("/owners/{owner_id}/statement", ["GET"]),
        ("/reservations", ["POST"]),
        ("/reservations/{reservation_id}", ["GET"]),
        ("/reservations/{reservation_id}/cancel", ["POST"]),
    ]:
        app.add_api_route(route_path, handle, methods=methods)

    dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")
    if os.path.isdir(dist):
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    app.state.service = service
    app.state.is_fastapi = True
    return app


app = build_app()
