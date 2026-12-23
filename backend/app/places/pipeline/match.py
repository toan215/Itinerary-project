"""Decide which records from different sources describe the same place."""

import re
from difflib import SequenceMatcher
from math import asin, cos, floor, radians, sin, sqrt

from app.places.pipeline.categories import group
from app.places.pipeline.normalize import normalize_name
from app.places.pipeline.record import Record

SAME_NAME_M = 100
SIMILAR_NAME_M = 50
SIMILARITY = 0.85
PHONE_M = 200

_SOURCE_RANK = {"osm": 0, "overture": 1, "foursquare": 2}
# About 320 m in Da Nang, more than the widest match distance, so the eight
# neighbouring cells hold every possible partner
_CELL_DEG = 0.003
_EARTH_M = 6_371_000


def distance_m(a: Record, b: Record) -> float:
    """Great-circle distance between two records, in metres."""
    lat_a, lat_b = radians(a.lat), radians(b.lat)
    h = (
        sin((lat_b - lat_a) / 2) ** 2
        + cos(lat_a) * cos(lat_b) * sin(radians(b.lng - a.lng) / 2) ** 2
    )
    return 2 * _EARTH_M * asin(sqrt(h))


def same_place(a: Record, b: Record) -> bool:
    """True when two records are close enough and alike enough to be one place."""
    distance = distance_m(a, b)
    if distance > PHONE_M:
        return False
    group_a, group_b = group(a.category), group(b.category)
    if group_a and group_b and group_a != group_b:
        return False
    name_a, name_b = normalize_name(a.name), normalize_name(b.name)
    # "Bé Ni 2" is another place than "Bé Ni", even when they share a phone
    if re.findall(r"\d+", name_a) != re.findall(r"\d+", name_b):
        return False
    if set(a.phones) & set(b.phones):
        return True
    if not name_a or not name_b or distance > SAME_NAME_M:
        return False
    if name_a == name_b:
        return True
    return (
        distance <= SIMILAR_NAME_M
        and SequenceMatcher(None, name_a, name_b).ratio() >= SIMILARITY
    )


def _cell(record: Record) -> tuple[int, int]:
    return floor(record.lat / _CELL_DEG), floor(record.lng / _CELL_DEG)


def cluster(records: list[Record]) -> list[list[Record]]:
    """Group records of the same place; the first record of a group is its best source.

    Categorised records come first, so one without a category never leads them.
    """
    clusters: list[list[Record]] = []
    # cell -> indexes of the clusters whose first record lies in it
    grid: dict[tuple[int, int], list[int]] = {}
    for record in sorted(
        records, key=lambda r: (r.category is None, _SOURCE_RANK[r.source], r.source_id)
    ):
        row, col = _cell(record)
        nearby = sorted(
            index
            for dr in (-1, 0, 1)
            for dc in (-1, 0, 1)
            for index in grid.get((row + dr, col + dc), ())
        )
        # Only the first record is compared, so a row of neighbours cannot chain
        match = next((i for i in nearby if same_place(clusters[i][0], record)), None)
        if match is None:
            grid.setdefault((row, col), []).append(len(clusters))
            clusters.append([record])
        else:
            clusters[match].append(record)
    return clusters
