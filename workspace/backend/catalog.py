"""Catalog shaping for the slip map and summary endpoint."""
from .serialization import dock_view, slip_view


def build_catalog(slip_rows, amenities_by_slip):
    slips = [
        slip_view(row, amenities_by_slip.get(int(row["id"]), []))
        for row in slip_rows
    ]
    return {"slips": slips, "count": len(slips)}


def build_summary(dock_rows, slip_counts, slip_rows, amenity_rows=()):
    docks = []
    for row in dock_rows:
        view = dock_view(row)
        view["slip_count"] = slip_counts.get(row["code"], 0)
        docks.append(view)
    power_counts = {}
    longest = 0.0
    for row in slip_rows:
        power = int(row["power_amps"])
        power_counts[str(power)] = power_counts.get(str(power), 0) + 1
        longest = max(longest, float(row["max_length_m"]))
    amenity_counts = {}
    for row in amenity_rows:
        name = row["amenity"]
        amenity_counts[name] = amenity_counts.get(name, 0) + 1
    return {
        "docks": docks,
        "amenity_counts": amenity_counts,
        "slip_count": len(slip_rows),
        "power_counts": power_counts,
        "longest_slip_m": longest,
    }


def filter_slips(slips, dock=None, min_power=None, min_length=None):
    result = []
    for slip in slips:
        if dock and slip["dock"] != dock:
            continue
        if min_power is not None and slip["power_amps"] < min_power:
            continue
        if min_length is not None and slip["max_length_m"] < min_length:
            continue
        result.append(slip)
    return result
