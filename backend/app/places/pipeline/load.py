"""Decide what goes into the database. No database access here."""

from collections import Counter

from app.places.pipeline.merge import PREFIX

# What the backend and later steps read from places_metadata.raw_data
_EXTRAS = ("socials", "opening_hours", "description", "confidence")


def assign_ids(places: list[dict], existing: dict[tuple[str, str], str]) -> list[dict]:
    """Give a place the id it already has, found through any of its source records.

    `existing` maps (source, source_id) to place_id. An id goes to one place only: the one
    holding the record the id is named after, since that is what people saved; else the one
    sharing the most source records with it, then the earlier one.
    """
    claims = []  # (not named, -shared records, position, old id)
    for index, place in enumerate(places):
        shared = Counter(existing[key] for s in place["sources"] if (key := tuple(s)) in existing)
        named = {f"{PREFIX[s]}_{i}" for s, i in place["sources"]}
        claims.extend((old not in named, -count, index, old) for old, count in shared.items())

    ids: dict[int, str] = {}
    taken: set[str] = set()
    for _, _, index, old in sorted(claims):
        if index not in ids and old not in taken:
            ids[index] = old
            taken.add(old)

    for index, place in enumerate(places):
        if index in ids:
            continue
        place_id, n = place["place_id"], 2
        # A split place may be led by the record the old id was named after
        while place_id in taken:
            place_id, n = f"{place['place_id']}_{n}", n + 1
        ids[index] = place_id
        taken.add(place_id)

    return [{**place, "place_id": ids[index]} for index, place in enumerate(places)]


def to_row(place: dict) -> dict:
    """The places_metadata columns for one merged place."""
    raw = {
        "source": place["sources"][0][0],
        "phone": next(iter(place["phones"]), None),
        "website": next(iter(place["websites"]), None),
        **{key: place[key] for key in _EXTRAS},
    }
    columns = ("place_id", "name", "name_vi", "category", "address", "lat", "lng", "is_published")
    return {
        **{key: place[key] for key in columns},
        "raw_data": {k: v for k, v in raw.items() if v not in (None, "", [])},
    }


def vanished(existing_ids: set[str], new_ids: set[str]) -> set[str]:
    """Places in the database that the sources no longer have."""
    return existing_ids - new_ids


def lost_sources(new: dict[str, int], old: dict[str, int]) -> list[str]:
    """Sources that now give under half the records they gave at the last load.

    The total alone misses this: losing all of OSM hides about a tenth of the places.
    """
    return sorted(source for source, count in old.items() if new.get(source, 0) * 2 < count)


def too_few(new_published: int, old_published: int) -> bool:
    """True when the load would hide over half of what is shown now, a sign a source broke."""
    return new_published * 2 < old_published
