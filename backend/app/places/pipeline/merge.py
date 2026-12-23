"""Turn the records of one place into the place LocalMate keeps."""

from app.places.pipeline.record import Record

_PREFIX = {"osm": "osm", "overture": "ovt", "foursquare": "fsq"}
MIN_CONFIDENCE = 0.5


def _first(group: list[Record], field: str):
    """The value from the best source that has one."""
    return next((v for r in group if (v := getattr(r, field))), None)


def _union(group: list[Record], field: str) -> list[str]:
    return list(dict.fromkeys(v for r in group for v in getattr(r, field)))


def merge(group: list[Record]) -> dict:
    """Merge one `cluster` group, whose first record is its best source."""
    best = group[0]
    category = _first(group, "category")
    confidence = max((r.confidence for r in group if r.confidence is not None), default=None)
    # Only a record that says what the place is can vouch for it
    known = [r for r in group if r.category]
    sources = {r.source for r in known}
    trusted = (
        len(sources) > 1
        or "osm" in sources
        or any((r.confidence or 0) >= MIN_CONFIDENCE for r in known)
    )
    return {
        "place_id": f"{_PREFIX[best.source]}_{best.source_id}",
        "name": best.name,
        "name_vi": _first(group, "name_vi"),
        "category": category,
        "address": _first(group, "address"),
        "lat": best.lat,
        "lng": best.lng,
        "phones": _union(group, "phones"),
        "websites": _union(group, "websites"),
        "socials": _union(group, "socials"),
        "opening_hours": _first(group, "opening_hours"),
        "description": _first(group, "description"),
        "confidence": confidence,
        "sources": [[r.source, r.source_id] for r in group],
        # A place without a category is never trusted; one reported closed is never shown
        "is_published": trusted and not any(r.closed for r in group),
    }
