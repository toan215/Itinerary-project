"""Numbers that say how much of the area the merged places cover."""

from collections import Counter
from math import floor

from app.places.pipeline.normalize import normalize_name
from app.places.pipeline.record import Record

_SOURCES = ("osm", "overture", "foursquare")
_CELL_PER_DEG = 100  # cells of 0.01°, about 1.1 km


def _estimate(source_sets: list[set[str]]) -> int | None:
    """Chapman estimate of all places, from how many OSM and Overture both know."""
    osm = sum("osm" in s for s in source_sets)
    overture = sum("overture" in s for s in source_sets)
    both = sum({"osm", "overture"} <= s for s in source_sets)
    if not both:
        return None
    return round((osm + 1) * (overture + 1) / (both + 1) - 1)


def _cell(place: dict) -> str:
    """South-west corner of the 0.01° cell. Rounding first keeps 16.06 out of 16.05."""
    return ",".join(
        f"{floor(round(place[key] * _CELL_PER_DEG, 6)) / _CELL_PER_DEG:.2f}"
        for key in ("lat", "lng")
    )


def _checklist(places: list[dict], names: list[str]) -> dict:
    """Which well-known names appear, as whole words, in the name of a published place."""
    # The spaces around both sides stop "sea" from matching inside "seaside"
    published = [
        f" {normalize_name(name, keep_towns=True)} "
        for p in places
        if p["is_published"]
        for name in (p["name"], p.get("name_vi"))
        if name
    ]
    wanted = [(name, needle) for name in names if (needle := normalize_name(name, keep_towns=True))]
    missing = [
        name for name, needle in wanted if not any(f" {needle} " in full for full in published)
    ]
    return {"found": len(wanted) - len(missing), "total": len(wanted), "missing": missing}


def build_report(records: list[Record], places: list[dict], checklist: list[str]) -> dict:
    """Summarise the collected records and the places merged from them."""
    # Uncategorised records are mostly not places a visitor looks for, so they
    # would distort the coverage numbers
    categorised = [p for p in places if p["category"]]
    source_sets = [{source for source, _ in p["sources"]} for p in categorised]
    return {
        "records_by_source": dict(Counter(r.source for r in records)),
        "places": len(places),
        "published": sum(p["is_published"] for p in places),
        "by_category": dict(Counter(p["category"] or "none" for p in places).most_common()),
        # Places per exact combination of sources that know them
        "overlap": dict(Counter("+".join(sorted(s, key=_SOURCES.index)) for s in source_sets)),
        "estimate": _estimate(source_sets),
        "unmapped": dict(Counter(
            f"{r.source}:{r.raw_category}" for r in records if not r.category and r.raw_category
        ).most_common()),
        "website": sum(bool(p["is_published"] and p["websites"]) for p in places),
        "checklist": _checklist(places, checklist),
        "cells": dict(Counter(_cell(p) for p in categorised).most_common()),
    }
