"""Read places from a Foursquare OS Places export in JSON Lines.

Data © Foursquare Labs, Inc., Apache-2.0.
"""

import json
from collections.abc import Iterable
from pathlib import Path

from app.places.pipeline.areas import in_areas
from app.places.pipeline.categories import from_foursquare
from app.places.pipeline.normalize import normalize_phone
from app.places.pipeline.record import Record

# The export gives an account id or handle, not a link
_SOCIALS = {
    "facebook_id": "https://www.facebook.com/",
    "instagram": "https://www.instagram.com/",
}


def _record(row: dict) -> Record | None:
    """Convert one row. Returns None when it has no name or is outside the areas."""
    name, lat, lng = row.get("name"), row.get("latitude"), row.get("longitude")
    if not name or lat is None or lng is None or not in_areas(lat, lng):
        return None

    labels = row.get("fsq_category_labels") or []
    phone = normalize_phone(row.get("tel") or "")
    address = [part for part in (row.get("address"), row.get("locality")) if part]
    return Record(
        source="foursquare",
        source_id=row["fsq_place_id"],
        name=name,
        lat=lat,
        lng=lng,
        license="Apache-2.0",
        raw_category=labels[0] if labels else "",
        category=from_foursquare(labels),
        address=", ".join(address) or None,
        phones=(phone,) if phone else (),
        websites=(row["website"],) if row.get("website") else (),
        socials=tuple(f"{url}{row[key]}" for key, url in _SOCIALS.items() if row.get(key)),
        closed=bool(row.get("date_closed")),
    )


def parse(rows: Iterable[dict]) -> list[Record]:
    """Records from export rows."""
    return [record for record in map(_record, rows) if record]


def load(path: Path) -> list[Record]:
    """Records from a JSON Lines export. A missing file means no export: []."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as lines:
        return parse(json.loads(line) for line in lines if line.strip())
