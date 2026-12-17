"""Load Da Nang places from OpenStreetMap into the database.

Usage (from backend/):
    python scripts/import_osm.py --dry-run          # fetch and count, no database
    python scripts/import_osm.py --skip-embeddings  # places only
    python scripts/import_osm.py                    # places and search embeddings

Safe to run again: places are updated in place and only new or changed text is embedded.
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.places.osm import (  # noqa: E402
    OVERPASS_QUERY,
    build_source_text,
    content_hash,
    element_to_place,
    needs_embedding,
)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
BATCH_SIZE = 50
MAX_RETRIES = 6

UPSERT_PLACE = """
    INSERT INTO places_metadata (place_id, name, name_vi, category, address, lat, lng, tags, raw_data)
    VALUES (:place_id, :name, :name_vi, :category, :address, :lat, :lng,
            CAST(:tags AS text[]), CAST(:raw_data AS jsonb))
    ON CONFLICT (place_id) DO UPDATE SET
        name = EXCLUDED.name,
        name_vi = EXCLUDED.name_vi,
        category = EXCLUDED.category,
        address = EXCLUDED.address,
        lat = EXCLUDED.lat,
        lng = EXCLUDED.lng,
        tags = EXCLUDED.tags,
        raw_data = EXCLUDED.raw_data,
        updated_at = NOW()
"""

UPSERT_EMBEDDING = """
    INSERT INTO place_text_embeddings (place_id, embedding, content_type, source_text, content_hash)
    VALUES (:place_id, CAST(:embedding AS vector), 'master', :source_text, :content_hash)
    ON CONFLICT (place_id, content_type) DO UPDATE SET
        embedding = EXCLUDED.embedding,
        source_text = EXCLUDED.source_text,
        content_hash = EXCLUDED.content_hash,
        created_at = NOW()
"""


def fetch_places() -> list[dict]:
    response = httpx.post(
        OVERPASS_URL,
        data={"data": OVERPASS_QUERY},
        headers={"User-Agent": "LocalMate-import/0.3"},
        timeout=180.0,
    )
    response.raise_for_status()
    places = {}
    for element in response.json()["elements"]:
        place = element_to_place(element)
        if place:
            places[place["place_id"]] = place
    return list(places.values())


async def embed_with_retry(texts: list[str]) -> list[list[float]]:
    from google.genai.errors import APIError

    from app.shared.integrations.embedding_client import embedding_client

    for attempt in range(MAX_RETRIES):
        try:
            return await embedding_client.embed_texts(texts)
        except APIError as error:
            if error.code not in (429, 500, 503) or attempt == MAX_RETRIES - 1:
                raise
            wait = 15 * 2**attempt
            print(f"  Gemini returned {error.code}, waiting {wait}s")
            await asyncio.sleep(wait)
    raise RuntimeError("unreachable")


async def store(places: list[dict], with_embeddings: bool) -> None:
    from sqlalchemy import text

    from app.shared.db.session import engine

    try:
        rows = [{**p, "raw_data": json.dumps(p["raw_data"], ensure_ascii=False)} for p in places]
        async with engine.begin() as connection:
            await connection.execute(text(UPSERT_PLACE), rows)
        print(f"Saved {len(rows)} places")

        if not with_embeddings:
            return

        async with engine.connect() as connection:
            result = await connection.execute(
                text("SELECT place_id, content_hash FROM place_text_embeddings WHERE content_type = 'master'")
            )
            existing = {row.place_id: row.content_hash for row in result}

        todo = needs_embedding(places, existing)
        print(f"Embedding {len(todo)} places ({len(places) - len(todo)} already done)")

        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            texts = [build_source_text(p) for p in batch]
            vectors = await embed_with_retry(texts)
            if len(vectors) != len(texts):
                raise RuntimeError(f"Asked for {len(texts)} embeddings, got {len(vectors)}")
            # One transaction per batch, so an interrupted run keeps what it has finished
            async with engine.begin() as connection:
                await connection.execute(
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
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="fetch and count only")
    parser.add_argument("--skip-embeddings", action="store_true", help="save places without embeddings")
    parser.add_argument("--limit", type=int, help="only the first N places")
    args = parser.parse_args()

    places = fetch_places()[: args.limit]
    print(f"Fetched {len(places)} places")
    for category, count in Counter(p["category"] for p in places).most_common():
        print(f"  {count:5d}  {category}")

    if not args.dry_run:
        asyncio.run(store(places, with_embeddings=not args.skip_embeddings))


if __name__ == "__main__":
    main()
