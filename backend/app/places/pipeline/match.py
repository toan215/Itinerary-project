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
OWN_SIMILARITY = 0.8
HOUSE_NUMBER_M = 30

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
    r"kitchen|boutique|shop|store|beauty|workstation|cong ty|tnhh|nha nghi|tap hoa|and|the|kafe|hoian|pho hoi|"
    r"vietnam|viet nam)\b"
)


# Dishes and everyday words that hundreds of names share; alone they identify no one
_COMMON = frozenset(
    "mi quang banh bun cha ca com ga hai san cao lau pho oc nuong chay che bbq beach seafood "
    "food vegan vegetarian hoa tai da nang may xe in nha an to va bia tam".split()
)


def _core(name: str) -> list[str]:
    return _TYPE_WORDS.sub(" ", name).split()


# A street address or branch tacked on after a dash: "Cơm Gà Trần Tống - 107 Phạm Văn Nghị"
_ADDRESS_TAIL = re.compile(r"(?<=\S)\s+[-–|,]\s*(\d{2,})\s+\D.*$")

# Neighbourhoods that any number of businesses name themselves after
_AREAS = tuple(
    set(area.split(" "))
    for area in (
        "my khe,son tra,cam thanh,cua dai,an bang,my an,hai chau,ngu hanh son,"
        "cam an,cam chau,tan an,minh an,non nuoc"
    ).split(",")
)


def _comparable(name: str) -> str:
    """The normalised name without an address tail or a booking chain's room code."""
    plain = normalize_name(_ADDRESS_TAIL.sub("", name))
    return " ".join(re.sub(r"\boyo \d+\b", " ", plain).split()) or plain


def _identifying(words: set[str]) -> set[str]:
    """The words that are neither a dish, an everyday word nor a neighbourhood."""
    found = set()
    for area in _AREAS:
        if area <= words:
            found |= area
    return words - found - _COMMON


def _other_address(a: str, b: str) -> bool:
    """Both names give a street number and the numbers differ."""
    tail_a, tail_b = _ADDRESS_TAIL.search(a), _ADDRESS_TAIL.search(b)
    return bool(tail_a and tail_b) and tail_a[1] != tail_b[1]


def _house_number_only(a: str, b: str) -> bool:
    """One name is the other plus a street number; "Bé Ni 2" is a branch, not a number."""
    short, long = sorted((a.split(), b.split()), key=len)
    extra = [w for w in long if w not in short]
    return (
        len(long) == len(short) + 1
        and len(extra) == 1
        and extra[0].isdigit()
        and int(extra[0]) >= 10
        and bool(_core(" ".join(short)))
        and not set(_core(" ".join(short))) <= _COMMON
    )


def _markers(name: str) -> list[str]:
    """Numbers, and a closing single letter: "Tower A" and "Tower B" are two places."""
    words = name.split()
    last = words[-1:] if len(words) > 1 and len(words[-1]) == 1 else []
    return re.findall(r"\d+", name) + last


def _alike(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _own_alike(a: list[str], b: list[str]) -> bool:
    """What is left after the dish and common words both names use must be alike too.

    Without this "Bún Chả Cá Bà Lữ" and "Bún Chả Cá Bà Ân" are nearly the same string.
    """
    # Only words both use are dropped, so "hoamy" still equals "hoa my"
    shared = set(a) & set(b) & _COMMON
    own_a = "".join(w for w in a if w not in shared)
    own_b = "".join(w for w in b if w not in shared)
    return _alike(own_a, own_b) >= OWN_SIMILARITY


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
    if _other_address(a.name, b.name):
        return False
    name_a, name_b = _comparable(a.name), _comparable(b.name)
    # "Bé Ni 2" is another place than "Bé Ni", even when they share a phone
    if _markers(name_a) != _markers(name_b):
        # A street number on one sign only, when the two are next door to each other
        return distance <= HOUSE_NUMBER_M and _house_number_only(name_a, name_b)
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
    both = bool(group_a and group_b and core_a and core_b)
    words_a, words_b = set(core_a), set(core_b)
    # Hotels add "Beach" freely; for a sight it is the whole point
    if group_a == group_b == "lodging":
        words_a, words_b = words_a - {"beach"} or words_a, words_b - {"beach"} or words_b
    if both and words_a == words_b and len(_identifying(words_a)) >= 2:
        return True
    if distance > SIMILAR_NAME_M:
        return False
    if _alike(name_a, name_b) >= SIMILARITY and _own_alike(core_a, core_b):
        return True
    if not both:
        return False
    short, long = sorted((words_a, words_b), key=len)
    # "Euro Star" is inside "Euro Star Riverside"; one shared word is too little
    if not _identifying(short):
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
