"""Decide which records from different sources describe the same place."""

import os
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


# Words that name a kind of business; what is left is what tells two places apart
_TYPE_WORDS = re.compile(
    r"\b(?:khach san|nha hang|ca phe|tra sua|can ho|sieu thi|hotel|hostel|homestay|villas?|"
    r"apartments?|resort|cafe|caphe|coffee|tea|restaurant|quan|tiem|ks|spa|massage|bar|"
    r"kitchen|boutique|shop|store|beauty|workstation|cong ty|tnhh|and|the)\b"
)


# Dishes and everyday words that hundreds of names share; alone they identify no one
_COMMON = frozenset(
    "mi quang banh bun cha ca com ga hai san cao lau pho oc nuong chay che bbq beach seafood "
    "food vegan vegetarian hoa tai da nang may xe in nha an to va".split()
)


def _core(name: str) -> list[str]:
    return _TYPE_WORDS.sub(" ", name).split()


def _markers(name: str) -> list[str]:
    """Numbers, and a closing single letter: "Tower A" and "Tower B" are two places."""
    words = name.split()
    last = words[-1:] if len(words) > 1 and len(words[-1]) == 1 else []
    return re.findall(r"\d+", name) + last


def _related(a: list[str], b: list[str]) -> bool:
    """One word in common, or the same opening letters ("LaMer", "La Mer")."""
    own_a = [w for w in a if w not in _COMMON]
    own_b = [w for w in b if w not in _COMMON]
    shared = {w for w in own_a if len(w) > 1} & set(own_b)
    if shared and 2 * len(shared) >= min(len(set(own_a)), len(set(own_b))):
        return True
    return len(os.path.commonprefix(["".join(own_a), "".join(own_b)])) >= 5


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
    if _markers(name_a) != _markers(name_b):
        return False
    core_a, core_b = _core(name_a), _core(name_b)
    # One owner often lists a cafe and a laundry under the same number
    unnamed = not name_a or not name_b
    if set(a.phones) & set(b.phones) and (
        unnamed or name_a == name_b or _related(core_a, core_b)
    ):
        return True
    if not name_a or not name_b or distance > SAME_NAME_M:
        return False
    if name_a == name_b:
        return True
    if distance > SIMILAR_NAME_M:
        return False
    if SequenceMatcher(None, name_a, name_b).ratio() >= SIMILARITY:
        return True
    if not (group_a and group_b and core_a and core_b):
        return False
    short, long = sorted((set(core_a), set(core_b)), key=len)
    # "Euro Star" is inside "Euro Star Riverside"; one shared word is too little
    if short <= _COMMON:
        return False
    return short == long or (len(short) >= 2 and short <= long)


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
