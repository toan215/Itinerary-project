"""Write the merged places into the database.

Usage (from backend/):
    python scripts/load_places.py                    # show what would change, write nothing
    python scripts/load_places.py --apply            # write places, in one transaction
    python scripts/load_places.py --embed --limit 100   # add search embeddings

Needs DATABASE_URL (backend/.env) and the place_sources migration. Places are never deleted:
one the sources no longer have is unpublished, and keeps its id.
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.places.pipeline.load import assign_ids, lost_sources, to_row, too_few, vanished  # noqa: E402
from app.places.pipeline.store import read_records  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "places"
BATCH_SIZE = 1000

UPSERT_PLACE = """
    INSERT INTO places_metadata
        (place_id, name, name_vi, category, address, lat, lng, is_published, raw_data)
    VALUES (:place_id, :name, :name_vi, :category, :address, :lat, :lng, :is_published,
            CAST(:raw_data AS jsonb))
    ON CONFLICT (place_id) DO UPDATE SET
        name = EXCLUDED.name,
        name_vi = EXCLUDED.name_vi,
        category = EXCLUDED.category,
        address = EXCLUDED.address,
        lat = EXCLUDED.lat,
        lng = EXCLUDED.lng,
        is_published = EXCLUDED.is_published,
        raw_data = EXCLUDED.raw_data,
        updated_at = NOW()
"""

UPSERT_SOURCE = """
    INSERT INTO place_sources (source, source_id, place_id, payload, license, fetched_at)
    VALUES (:source, :source_id, :place_id, CAST(:payload AS jsonb), :license, :fetched_at)
    ON CONFLICT (source, source_id) DO UPDATE SET
        place_id = EXCLUDED.place_id,
        payload = EXCLUDED.payload,
        license = EXCLUDED.license,
        fetched_at = EXCLUDED.fetched_at
"""


def read_places(data_dir: Path) -> tuple[list[dict], dict[tuple[str, str], dict]]:
    """Places that have a category, and the raw record behind each of their sources."""
    with (data_dir / "places.jsonl").open(encoding="utf-8") as lines:
        places = [p for p in map(json.loads, lines) if p["category"]]
    raw = {}
    for path in sorted((data_dir / "raw").glob("*.jsonl")):
        fetched_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        for record in read_records(path):
            raw[(record.source, record.source_id)] = {
                "payload": json.dumps(record.to_dict(), ensure_ascii=False),
                "license": record.license,
                "fetched_at": fetched_at,
            }
    return places, raw


def source_rows(places: list[dict], raw: dict) -> list[dict]:
    return [
        {"source": s, "source_id": i, "place_id": p["place_id"], **raw[(s, i)]}
        for p in places
        for s, i in p["sources"]
    ]


async def load(data_dir: Path, apply: bool) -> None:
    from sqlalchemy import text

    from app.shared.db.session import engine

    places, raw = read_places(data_dir)
    print(f"Database host: {engine.url.host}")
    async with engine.begin() as db:
        migrated = await db.scalar(text("SELECT to_regclass('public.place_sources') IS NOT NULL"))
        if apply and not migrated:
            raise SystemExit("place_sources does not exist: apply the migration first")

        existing, published, old_counts = {}, 0, {}
        if migrated:
            rows = await db.execute(text("SELECT source, source_id, place_id FROM place_sources"))
            existing = {(r.source, r.source_id): r.place_id for r in rows}
            published = await db.scalar(
                text("SELECT count(*) FROM places_metadata WHERE is_published")
            )
            # Only the records seen at the last load of each source; older ones are memory
            rows = await db.execute(
                text(
                    "SELECT source, count(*) AS n FROM place_sources JOIN ("
                    "SELECT source, max(fetched_at) AS fetched_at FROM place_sources "
                    "GROUP BY source) AS last_load USING (source, fetched_at) GROUP BY source"
                )
            )
            old_counts = {r.source: r.n for r in rows}
        old_ids = set((await db.execute(text("SELECT place_id FROM places_metadata"))).scalars())

        places = assign_ids(places, existing)
        new_ids = {p["place_id"] for p in places}
        gone = sorted(vanished(old_ids, new_ids))
        shown = sum(p["is_published"] for p in places)
        print(
            f"{len(places)} places ({shown} published): {len(new_ids - old_ids)} new, "
            f"{len(new_ids & old_ids)} updated, {len(gone)} to unpublish"
        )
        if too_few(shown, published):
            raise SystemExit(f"{shown} is under half of the {published} shown now, nothing written")
        sources = source_rows(places, raw)  # also in a dry run: raw files must match the merge
        if lost := lost_sources(Counter(r["source"] for r in sources), old_counts):
            raise SystemExit(
                f"{', '.join(lost)} gave under half the records of the last load, nothing written"
            )
        if not apply:
            print("Dry run, nothing written")
            return

        rows = [
            {**row, "raw_data": json.dumps(row["raw_data"], ensure_ascii=False)}
            for row in map(to_row, places)
        ]
        for start in range(0, len(rows), BATCH_SIZE):
            await db.execute(text(UPSERT_PLACE), rows[start : start + BATCH_SIZE])
        await db.execute(
            text("UPDATE places_metadata SET is_published = false WHERE place_id = ANY(:ids)"),
            {"ids": gone},
        )
        # Nothing is removed: a record that left and comes back still finds its old id
        for start in range(0, len(sources), BATCH_SIZE):
            await db.execute(text(UPSERT_SOURCE), sources[start : start + BATCH_SIZE])
        print(f"Written: {len(rows)} places, {len(sources)} source records")


async def embed(limit: int | None) -> None:
    from sqlalchemy import text

    from app.places.osm import build_source_text, content_hash, needs_embedding
    from app.shared.db.session import engine
    from import_osm import BATCH_SIZE as EMBED_BATCH, UPSERT_EMBEDDING, embed_with_retry

    async with engine.connect() as db:
        rows = await db.execute(
            text(
                "SELECT place_id, name, category, address, tags, raw_data FROM places_metadata "
                "WHERE is_published ORDER BY place_id"
            )
        )
        places = [dict(r) for r in rows.mappings()]
        rows = await db.execute(
            text("SELECT place_id, content_hash FROM place_text_embeddings WHERE content_type = 'master'")
        )
        done = {r.place_id: r.content_hash for r in rows}

    todo = needs_embedding(places, done)
    print(f"{len(todo)} of {len(places)} published places need an embedding")
    todo = todo[:limit]
    for start in range(0, len(todo), EMBED_BATCH):
        batch = todo[start : start + EMBED_BATCH]
        texts = [build_source_text(p) for p in batch]
        vectors = await embed_with_retry(texts)
        if len(vectors) != len(texts):
            raise RuntimeError(f"Asked for {len(texts)} embeddings, got {len(vectors)}")
        # One transaction per batch, so an interrupted run keeps what it has finished
        async with engine.begin() as db:
            await db.execute(
                text(UPSERT_EMBEDDING),
                [
                    {
                        "place_id": p["place_id"],
                        "embedding": "[" + ",".join(map(str, vector)) + "]",
                        "source_text": source,
                        "content_hash": content_hash(source),
                    }
                    for p, source, vector in zip(batch, texts, vectors)
                ],
            )
        print(f"  {start + len(batch)}/{len(todo)}")


async def run(args: argparse.Namespace) -> None:
    from app.shared.db.session import engine

    try:
        if args.embed:
            await embed(args.limit)
        else:
            await load(args.data_dir, args.apply)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true", help="write the places")
    action.add_argument("--embed", action="store_true", help="add embeddings to published places")
    parser.add_argument("--limit", type=int, help="with --embed, only this many")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="where the merged files are")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
