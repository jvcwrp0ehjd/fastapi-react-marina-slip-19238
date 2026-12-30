"""Marina service layer.

The baseline serves the slip catalog, dock summary, owner reads and
health reporting. Reservation endpoints exist in the route table and
answer 501 until the reservation feature is implemented.
"""
import copy

from .cache import CatalogCache
from .catalog import build_catalog, build_summary, filter_slips
from .config import load_settings
from .errors import invalid, not_found, not_implemented
from .health import deep_health, shallow_health
from .observability import RequestMetrics
from .pagination import page_payload, parse_page
from .repositories import DockRepository, OwnerRepository, SlipRepository
from .serialization import owner_view, slip_view
from .store import Conn
from .validation import float_field, int_field

CATALOG_CACHE_KEY = "marina:catalog:v1"


class MarinaService:
    def __init__(self, db_path=None, settings=None, cache=None, metrics=None):
        self.settings = settings or load_settings(db_path)
        self.db_path = db_path or self.settings.sqlite_path
        self.cache = cache or CatalogCache(self.settings)
        self.metrics = metrics or RequestMetrics()

    def _conn(self):
        return Conn(self.db_path, settings=self.settings)

    def _read(self, work):
        conn = self._conn()
        try:
            return work(conn)
        finally:
            conn.close()

    def health(self):
        return self._read(
            lambda conn: shallow_health(SlipRepository(conn).count())
        )

    def health_deep(self):
        def work(conn):
            return (
                SlipRepository(conn).count(),
                OwnerRepository(conn).count(),
            )

        slips, owners = self._read(work)
        return deep_health(
            self.settings, slips, owners, self.cache, self.metrics
        )

    def _catalog(self):
        cached = self.cache.get(CATALOG_CACHE_KEY)
        if cached is not None:
            return cached

        def work(conn):
            repo = SlipRepository(conn)
            return build_catalog(repo.list_all(), repo.amenities_by_slip())

        payload = self._read(work)
        self.cache.put(CATALOG_CACHE_KEY, payload)
        return payload

    def list_slips(self, query=None):
        query = query or {}
        dock = query.get("dock") or None
        if dock is not None and dock not in ("A", "B", "C", "D"):
            raise invalid("invalid_dock", "dock must be one of A, B, C, D")
        min_power = None
        if query.get("min_power") is not None:
            min_power = int_field(query, "min_power")
        min_length = None
        if query.get("min_length_m") is not None:
            min_length = float_field(query, "min_length_m")
        catalog = copy.deepcopy(self._catalog())
        slips = filter_slips(
            catalog["slips"],
            dock=dock,
            min_power=min_power,
            min_length=min_length,
        )
        return {"slips": slips, "count": len(slips)}

    def get_slip(self, slip_id):
        def work(conn):
            repo = SlipRepository(conn)
            row = repo.get(slip_id)
            if row is None:
                raise not_found("slip_not_found", "slip not found")
            return slip_view(row, repo.amenities_for(slip_id))

        return self._read(work)

    def catalog_summary(self):
        def work(conn):
            docks = DockRepository(conn)
            slips = SlipRepository(conn)
            return build_summary(
                docks.list_all(),
                docks.slip_counts(),
                slips.list_all(),
                slips.amenity_rows(),
            )

        return self._read(work)

    def list_owners(self, query=None):
        limit, offset = parse_page(query, self.settings)

        def work(conn):
            repo = OwnerRepository(conn)
            return repo.list_page(limit, offset), repo.count()

        rows, total = self._read(work)
        return page_payload(
            [owner_view(row) for row in rows], total, limit, offset
        )

    def get_owner(self, owner_id):
        def work(conn):
            row = OwnerRepository(conn).get(owner_id)
            if row is None:
                raise not_found("owner_not_found", "owner not found")
            return owner_view(row)

        return self._read(work)

    def availability(self, slip_id, arrive_at, depart_at):
        raise not_implemented("slip availability")

    def create_reservation(self, payload):
        raise not_implemented("reservation booking")

    def get_reservation(self, reservation_id):
        raise not_implemented("reservation lookup")

    def cancel_reservation(self, reservation_id, payload):
        raise not_implemented("reservation cancellation")

    def statement(self, owner_id, month):
        raise not_implemented("monthly statement")
