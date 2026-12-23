"""Collect places from the open sources into local files.

Usage (from backend/):
    python scripts/collect_places.py                  # every source
    python scripts/collect_places.py --source osm     # one source, may be repeated

Writes data/places/raw/<source>.jsonl and never touches the database. Overture needs
the optional packages: pip install -e .[pipeline]
"""

import argparse
import sys
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.places.pipeline import foursquare_source, osm_source, overture_source  # noqa: E402
from app.places.pipeline.record import Record  # noqa: E402
from app.places.pipeline.store import write_records  # noqa: E402

DATA_DIR = BACKEND / "data" / "places"
SOURCES = ("osm", "overture", "foursquare")


def collect(source: str, foursquare_file: Path, required: bool) -> list[Record] | None:
    """Records from one source, or None when there is nothing to collect from.

    A required Foursquare file, one the user named, must exist.
    """
    if source == "osm":
        with httpx.Client() as client:
            return osm_source.fetch(client)
    if source == "overture":
        return overture_source.fetch(DATA_DIR / "downloads")
    if not foursquare_file.exists():
        if required:
            raise FileNotFoundError(f"no export at {foursquare_file}")
        return None
    return foursquare_source.load(foursquare_file)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", action="append", choices=SOURCES,
                        help="source to collect, may be repeated (default: all)")
    parser.add_argument("--foursquare-file", type=Path, metavar="PATH",
                        help="Foursquare export (default: data/places/foursquare_export.jsonl)")
    parser.add_argument("--force", action="store_true",
                        help="replace a file even with under half as many records")
    args = parser.parse_args()
    foursquare_file = args.foursquare_file or DATA_DIR / "foursquare_export.jsonl"

    failed = False
    for source in dict.fromkeys(args.source or SOURCES):
        try:
            records = collect(source, foursquare_file, required=args.foursquare_file is not None)
            if records is None:
                print(f"{source}: skipped, no export at {foursquare_file}")
                continue
            write_records(DATA_DIR / "raw" / f"{source}.jsonl", records, force=args.force)
            print(f"{source}: {len(records)} records")
        except Exception as error:  # one broken source must not stop the others
            print(f"{source}: FAILED: {type(error).__name__}: {error}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
