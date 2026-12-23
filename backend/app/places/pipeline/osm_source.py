"""Collect places from OpenStreetMap through Overpass.

Data © OpenStreetMap contributors, available under the ODbL.
"""

import re
import time

import httpx

from app.places.osm import _address
from app.places.pipeline.areas import AREAS, in_areas
from app.places.pipeline.categories import from_osm
from app.places.pipeline.normalize import normalize_phone
from app.places.pipeline.record import Record

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
_TIMEOUT = 180.0
_RETRIES = 5
_FIRST_WAIT = 10  # seconds, doubled after each retry

# In the order that decides raw_category when an element has several of them
_SELECTORS = {
    "amenity": '"amenity"',
    "tourism": '"tourism"',
    "natural": '"natural"="beach"',
    "leisure": '"leisure"',
    "shop": '"shop"',
    "aeroway": '"aeroway"="aerodrome"',
    "historic": '"historic"',
}


def build_query(bbox: tuple[float, float, float, float]) -> str:
    """Overpass query for every named element of the kinds we list inside the box."""
    box = ",".join(map(str, bbox))  # south, west, north, east
    selectors = "\n".join(f'  nwr[{s}]["name"];' for s in _SELECTORS.values())
    return f"[out:json][timeout:170][bbox:{box}];\n(\n{selectors}\n);\nout tags center;\n"


def _values(tags: dict, keys: tuple[str, ...], separators: str) -> list[str]:
    """Every value under the keys, with multi-value tags split apart."""
    parts = (part.strip() for key in keys for part in re.split(separators, tags.get(key, "")))
    return [part for part in parts if part]


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(v for v in values if v))


def _raw_category(tags: dict) -> str:
    present = [(key, tags[key]) for key in _SELECTORS if key in tags]
    category = from_osm(tags)
    deciding = (item for item in present if category and from_osm(dict([item])) == category)
    key, value = next(deciding, present[0] if present else ("", ""))
    return f"{key}={value}" if key else ""


def _record(element: dict) -> Record | None:
    """Convert one element. Returns None when it has no name or is outside the areas."""
    tags = element.get("tags") or {}
    name = tags.get("name") or tags.get("name:vi")
    position = element.get("center") or element
    lat, lng = position.get("lat"), position.get("lon")
    if not name or lat is None or lng is None or not in_areas(lat, lng):
        return None

    phones = _values(tags, ("phone", "contact:phone", "contact:mobile"), r"[;,/]")
    return Record(
        source="osm",
        source_id=f"{element['type']}_{element['id']}",
        name=name,
        lat=lat,
        lng=lng,
        license="ODbL",
        raw_category=_raw_category(tags),
        category=from_osm(tags),
        name_vi=tags.get("name:vi"),
        address=_address(tags),
        phones=_unique(map(normalize_phone, phones)),
        # A URL may contain "," and "/", so only ";" separates them
        websites=_unique(_values(tags, ("website", "contact:website"), ";")),
        socials=_unique(
            _values(tags, ("contact:facebook", "contact:instagram", "contact:tiktok"), ";")
        ),
        opening_hours=tags.get("opening_hours"),
        description=tags.get("description:vi") or tags.get("description"),
    )


def parse(payload: dict) -> list[Record]:
    """Records from an Overpass answer. Raises ValueError when the answer is incomplete."""
    # Overpass answers 200 with a remark when it ran out of time or memory
    if "remark" in payload:
        raise ValueError(f"Overpass remark: {payload['remark']}")
    return [record for record in map(_record, payload["elements"]) if record]


def _ask(client: httpx.Client, query: str) -> dict:
    for attempt in range(_RETRIES + 1):
        response = client.post(
            OVERPASS_URL,
            data={"data": query},
            headers={"User-Agent": "LocalMate-import/0.3"},
            timeout=_TIMEOUT,
        )
        if response.status_code not in (429, 502, 504) or attempt == _RETRIES:
            break
        wait = _FIRST_WAIT * 2**attempt
        print(f"  Overpass returned {response.status_code}, waiting {wait}s")
        time.sleep(wait)
    response.raise_for_status()
    return response.json()


def fetch(client: httpx.Client) -> list[Record]:
    """Records from every area. An element in two areas appears once.

    Raises ValueError when an area has none.
    """
    records = {}
    for area, bbox in AREAS.items():
        found = parse(_ask(client, build_query(bbox)))
        if not found:
            raise ValueError(f"no records for {area}")
        print(f"  {area}: {len(found)} records")
        records.update({r.source_id: r for r in found})
    return list(records.values())
