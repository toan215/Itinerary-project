"""Merge the collected records into places and report how much they cover.

Usage (from backend/):
    python scripts/merge_places.py

Reads data/places/raw/<source>.jsonl and, if present, data/places/checklist_places.txt
(one well-known place name per line). Writes data/places/places.jsonl and
data/places/report.json, and never touches the database.
"""

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.places.pipeline.match import cluster  # noqa: E402
from app.places.pipeline.merge import merge  # noqa: E402
from app.places.pipeline.report import build_report  # noqa: E402
from app.places.pipeline.store import read_records  # noqa: E402

DATA_DIR = BACKEND / "data" / "places"
SOURCES = ("osm", "overture", "foursquare")


def main() -> int:
    # A Windows console or pipe may not be able to print Vietnamese names otherwise
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    records = []
    for source in SOURCES:
        found = read_records(DATA_DIR / "raw" / f"{source}.jsonl")
        if not found:
            print(f"{source}: no records")
        records += found
    if not records:
        print("nothing to merge, run scripts/collect_places.py first")
        return 1

    # Every place is kept; merge() leaves those without a category unpublished
    places = [merge(group) for group in cluster(records)]

    checklist_file = DATA_DIR / "checklist_places.txt"
    checklist = []
    if checklist_file.exists():
        # utf-8-sig drops the mark Windows Notepad may put before the first name
        lines = checklist_file.read_text(encoding="utf-8-sig").splitlines()
        checklist = [line.strip() for line in lines if line.strip()]

    report = build_report(records, places, checklist)
    with (DATA_DIR / "places.jsonl").open("w", encoding="utf-8") as out:
        for place in places:
            out.write(json.dumps(place, ensure_ascii=False) + "\n")
    text = json.dumps(report, ensure_ascii=False, indent=2)
    (DATA_DIR / "report.json").write_text(text + "\n", encoding="utf-8")

    print(text)
    print("Note: the sources are not independent, so the estimate is only a guide.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
