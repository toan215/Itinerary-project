"""Records kept in JSON Lines files, one record per line."""

import json
import os
from pathlib import Path

from app.places.pipeline.record import Record


class ShrunkError(Exception):
    """The new records look like a broken collection, so the file was left alone."""


def read_records(path: Path) -> list[Record]:
    """Records in the file. A missing file means none: []."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as lines:
        return [Record.from_dict(json.loads(line)) for line in lines if line.strip()]


def write_records(path: Path, records: list[Record], force: bool = False) -> None:
    """Replace the file with the records.

    Raises ShrunkError when there are none, or, unless forced, under half as many as before.
    """
    if not records:
        raise ShrunkError(f"no records, {path.name} left as it was")
    if not force:
        before = len(read_records(path))
        if len(records) < before / 2:
            raise ShrunkError(
                f"{len(records)} records is under half of the {before} in {path.name}, "
                "left as it was (--force replaces it)"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as out:
        for record in records:
            out.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
    os.replace(tmp, path)  # atomic, so readers never see half a file
