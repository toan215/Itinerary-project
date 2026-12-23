"""Collect places from Overture Maps with the official `overturemaps` tool.

Data © Overture Maps Foundation, licence per record.
"""

import json
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

from app.places.pipeline.areas import AREAS, in_areas
from app.places.pipeline.categories import from_overture
from app.places.pipeline.normalize import normalize_phone
from app.places.pipeline.record import Record

_DEFAULT_LICENSE = "CDLA-Permissive-2.0"


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(v for v in values if v))


def _record(feature: dict) -> Record | None:
    """Convert one feature. Returns None when it has no name or is outside the areas."""
    p = feature["properties"]
    names = p.get("names") or {}
    lng, lat = feature["geometry"]["coordinates"]
    if not names.get("primary") or not in_areas(lat, lng):
        return None

    hierarchy = (p.get("taxonomy") or {}).get("hierarchy") or []
    basic = p.get("basic_category")
    address = (p.get("addresses") or [{}])[0]
    licenses = sorted({s["license"] for s in p.get("sources") or [] if s.get("license")})
    return Record(
        source="overture",
        # The tool writes the id beside the properties
        source_id=feature.get("id") or p["id"],
        name=names["primary"],
        lat=lat,
        lng=lng,
        license=", ".join(licenses) or _DEFAULT_LICENSE,
        raw_category=basic or (hierarchy[-1] if hierarchy else ""),
        category=from_overture(hierarchy, basic, names["primary"]),
        # A map of language to name, written as a list of pairs
        name_vi=dict(names.get("common") or {}).get("vi"),
        address=", ".join(_unique([address.get("freeform"), address.get("locality")])) or None,
        phones=_unique(map(normalize_phone, p.get("phones") or [])),
        websites=_unique(p.get("websites") or []),
        socials=_unique(p.get("socials") or []),
        confidence=p.get("confidence"),
        closed=p.get("operating_status") == "permanently_closed",
    )


def parse(features: Iterable[dict]) -> list[Record]:
    """Records from GeoJSON features."""
    return [record for record in map(_record, features) if record]


def _download(bbox: tuple[float, float, float, float], path: Path) -> list[Record]:
    south, west, north, east = bbox
    # The tool writes nothing when it finds no data, which must not leave old data to be read
    path.unlink(missing_ok=True)
    subprocess.run(
        [sys.executable, "-m", "overturemaps", "download",
         f"--bbox={west},{south},{east},{north}",
         "-f", "geojsonseq", "--type=place", "-o", str(path)],
        check=True,
    )
    with path.open(encoding="utf-8") as lines:
        # GeoJSON sequences may start each line with a record separator
        texts = (line.strip("\x1e \r\n") for line in lines)
        return parse(json.loads(text) for text in texts if text)


def fetch(workdir: Path) -> list[Record]:
    """Records from every area, downloaded into workdir. A place in two areas appears once.

    Raises ValueError when an area has none.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    records = {}
    for area, bbox in AREAS.items():
        path = workdir / f"overture_{area}.geojsonseq"
        found = _download(bbox, path)
        if not found:
            raise ValueError(f"no records for {area}")
        print(f"  {area}: {len(found)} records")
        records.update({r.source_id: r for r in found})
    return list(records.values())
