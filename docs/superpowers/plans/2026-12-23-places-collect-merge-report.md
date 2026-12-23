# Places Collect, Merge and Coverage Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Collect places from OpenStreetMap, Overture and Foursquare into local files, merge duplicates, and print a coverage report, without touching the database.

**Architecture:** One adapter per source turns raw data into a common `Record`. Pure functions match, merge and report. Two command-line scripts do the I/O.

**Tech Stack:** Python 3.11, standard library, `httpx` (already a dependency), `overturemaps` CLI (optional dependency group), pytest.

**Spec:** `docs/superpowers/specs/2026-12-23-places-data-pipeline-design.md` (step 1 of "Thứ tự làm")

## Global Constraints

- New packages go only in the optional dependency group `pipeline`; the deployed API gains none.
- No database access and no Gemini calls anywhere in this plan.
- No automated collection from Google, Facebook, Instagram, TikTok or booking sites.
- Tests never call the network.
- `backend/app/places/osm.py` and `backend/scripts/import_osm.py` keep working unchanged.
- Output goes to `backend/data/places/`, which is git-ignored.
- `place_id` prefixes: `osm_`, `ovt_`, `fsq_`.
- Publish rule: confirmed by two sources, or present in OSM, or confidence at least 0.5.
- Leave existing Vietnamese strings byte-for-byte unchanged.
- All commands run from `backend/`.

## Review Focus

1. Two branches of one chain 300 m apart must stay two places (Task 6).
2. "Bé Ni" and "Bé Ni 2" next door must stay two places (Task 6).
3. The same Vietnamese name typed composed and decomposed must match (Task 1).
4. Overpass answering 200 with a `remark` (timed out, partial data) must count as a failure (Task 3).
5. A source suddenly returning under half the previous records must not overwrite the old file (Task 5).

---

### Task 1: Record, areas and name normalisation

**Files:**
- Create: `app/places/pipeline/__init__.py`, `record.py`, `areas.py`, `normalize.py` (all in `app/places/pipeline/`)
- Modify: `pyproject.toml` (add `pipeline = ["overturemaps>=2.2"]` under optional dependencies), `.gitignore` (add `data/`)
- Test: `tests/test_pipeline_normalize.py`

**Interfaces:**
- Produces:
  - `record.Record`, a frozen dataclass: `source: str` (`"osm" | "overture" | "foursquare"`), `source_id: str`, `name: str`, `lat: float`, `lng: float`, `license: str`, `raw_category: str = ""`, `category: str | None = None`, `name_vi: str | None = None`, `address: str | None = None`, `phones: tuple[str, ...] = ()`, `websites: tuple[str, ...] = ()`, `socials: tuple[str, ...] = ()`, `opening_hours: str | None = None`, `description: str | None = None`, `confidence: float | None = None`, `closed: bool = False`; plus `to_dict() -> dict` and `Record.from_dict(d: dict) -> Record`
  - `areas.AREAS: dict[str, tuple[float, float, float, float]]` as (south, west, north, east): `"da_nang": (15.92, 107.95, 16.20, 108.35)`, `"hoi_an": (15.84, 108.27, 15.93, 108.42)`; `areas.in_areas(lat, lng) -> bool`
  - `normalize.normalize_name(name: str) -> str`, `normalize.normalize_phone(phone: str) -> str | None`

- [ ] **Step 1: Set up the environment**

Run: `python -m venv .venv` then `.venv/Scripts/python -m pip install -e ".[dev,pipeline]"` then `.venv/Scripts/python -m pytest -q`
Expected: existing tests pass (record any that already fail; do not fix them here).

- [ ] **Step 2: Write the failing tests**

```python
def test_composed_and_decomposed_vietnamese_names_match():
    name = "Quán Bé Ni"
    assert normalize_name(unicodedata.normalize("NFD", name)) == normalize_name(name) == "be ni"

def test_d_with_stroke_and_punctuation():
    assert normalize_name("Đặc Sản Trần - Đà Nẵng") == "dac san tran"

def test_name_made_only_of_generic_words_is_kept():
    assert normalize_name("Cà Phê") == "ca phe"

def test_phone_forms_are_equal():
    assert normalize_phone("0905 123 456") == normalize_phone("+84 905-123-456") == "84905123456"

def test_short_or_empty_phone_is_ignored():
    assert normalize_phone("123") is None

def test_record_survives_a_round_trip():
    record = Record("osm", "node_1", "A", 16.0, 108.2, "ODbL", phones=("84905123456",))
    assert Record.from_dict(json.loads(json.dumps(record.to_dict()))) == record

def test_areas():
    assert in_areas(16.06, 108.22) and in_areas(15.877, 108.33)
    assert not in_areas(15.57, 108.47)
```

- [ ] **Step 3: Run `.venv/Scripts/python -m pytest tests/test_pipeline_normalize.py -v`** Expected: FAIL, module not found.
- [ ] **Step 4: Implement.** Generic words removed as whole words: `quan`, `nha hang`, `cafe`, `coffee`, `ca phe`, `restaurant`, `hotel`, `khach san`, `da nang`, `danang`, `hoi an`. A phone needs at least 9 digits; a leading `0` becomes `84`.
- [ ] **Step 5: Run the same tests.** Expected: PASS.
- [ ] **Step 6: Commit** `feat: add the places pipeline record and name normalisation`

### Task 2: Categories

**Files:**
- Create: `app/places/pipeline/categories.py`
- Test: `tests/test_pipeline_categories.py`

**Interfaces:**
- Consumes: `app.places.osm.to_category(tags: dict) -> str | None`
- Produces: `from_osm(tags: dict) -> str | None`, `from_overture(hierarchy: list[str], basic: str | None) -> str | None`, `from_foursquare(labels: list[str]) -> str | None`, `group(category: str | None) -> str | None` (`food`, `lodging`, `sight`, `shopping`, `service`, `transport`)

New category names beyond the existing ones: `Market`, `Souvenir shop`, `Shopping mall`, `Spa`, `Entertainment`, `Historic site`, `Transport`.

- [ ] **Step 1: Write the failing tests**

```python
def test_osm_keeps_existing_names_and_adds_new_kinds():
    assert from_osm({"amenity": "cafe"}) == "Coffee shop"
    assert from_osm({"amenity": "marketplace"}) == "Market"
    assert from_osm({"historic": "memorial"}) == "Historic site"
    assert from_osm({"shop": "gift"}) == "Souvenir shop"
    assert from_osm({"shop": "car_repair"}) is None

def test_overture_uses_the_most_specific_known_code():
    assert from_overture(["food_and_drink", "restaurant", "seafood_restaurant"], None) == "Seafood restaurant"
    assert from_overture(["food_and_drink", "non_alcoholic_beverage_venue", "coffee_shop"], "coffee_shop") == "Coffee shop"
    assert from_overture(["services_and_business", "home_service", "appliance_repair_service"], "home_service") is None

def test_foursquare_labels():
    assert from_foursquare(["Dining and Drinking > Cafe, Coffee, and Tea House > Coffee Shop"]) == "Coffee shop"

def test_groups():
    assert group("Coffee shop") == "food" and group("Hotel") == "lodging" and group(None) is None
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_categories.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement** with plain lookup tables. Overture: walk `hierarchy` from the end, then try `basic`. Foursquare: split each label on ` > ` and walk from the end.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: map source categories to LocalMate categories`

### Task 3: OpenStreetMap adapter

**Files:**
- Create: `app/places/pipeline/osm_source.py`
- Test: `tests/test_pipeline_osm_source.py`

**Interfaces:**
- Consumes: `Record`, `AREAS`, `from_osm`, `normalize_phone`
- Produces: `build_query(bbox) -> str`, `parse(payload: dict) -> list[Record]` (raises `ValueError` on `remark`), `fetch(client: httpx.Client) -> list[Record]` (both areas, duplicates removed by `source_id`)

- [ ] **Step 1: Write the failing tests**

```python
NODE = {"type": "node", "id": 7, "lat": 16.06, "lon": 108.22,
        "tags": {"name": "A", "amenity": "cafe", "phone": "0905123456;0905000111"}}

def test_node_becomes_a_record():
    [record] = parse({"elements": [NODE]})
    assert (record.source_id, record.category, record.license) == ("node_7", "Coffee shop", "ODbL")
    assert record.phones == ("84905123456", "84905000111")

def test_unnamed_or_unplaced_elements_are_skipped():
    assert parse({"elements": [{"type": "node", "id": 1, "tags": {"amenity": "cafe"}}]}) == []

def test_partial_answer_is_an_error():
    with pytest.raises(ValueError, match="remark"):
        parse({"elements": [NODE], "remark": "runtime error: Query timed out"})
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_osm_source.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement.** Keys queried, named elements only: `amenity`, `tourism`, `shop`, `historic`, `leisure`, `natural=beach`, `aeroway=aerodrome`; `out tags center;`. Ways and relations use `center`. `raw_category` is `key=value`. `fetch` retries 429, 502, 504 up to 5 times with doubling waits from 10 s, `User-Agent: LocalMate-import/0.3`, timeout 180 s.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: collect places from OpenStreetMap`

### Task 4: Overture and Foursquare adapters

**Files:**
- Create: `app/places/pipeline/overture_source.py`, `app/places/pipeline/foursquare_source.py`
- Test: `tests/test_pipeline_open_sources.py`

**Interfaces:**
- Consumes: `Record`, `AREAS`, `in_areas`, `from_overture`, `from_foursquare`, `normalize_phone`
- Produces: `overture_source.parse(features: Iterable[dict]) -> list[Record]`, `overture_source.fetch(workdir: Path) -> list[Record]`, `foursquare_source.parse(rows: Iterable[dict]) -> list[Record]`, `foursquare_source.load(path: Path) -> list[Record]` (JSON Lines export; missing file returns `[]`)

- [ ] **Step 1: Check the CLI.** Run `.venv/Scripts/overturemaps download --help`. Expected: `--bbox` (west,south,east,north), `-f` with a GeoJSON sequence format, `--type=place`, `-o`. If the format name differs from `geojsonseq`, use what the help shows.
- [ ] **Step 2: Write the failing tests**

```python
FEATURE = {"geometry": {"type": "Point", "coordinates": [108.22, 16.06]}, "properties": {
    "id": "abc", "names": {"primary": "A"}, "taxonomy": {"hierarchy": ["food_and_drink", "coffee_shop"]},
    "basic_category": "coffee_shop", "confidence": 0.4, "operating_status": "permanently_closed",
    "phones": ["+84905123456"], "websites": None, "addresses": [{"freeform": "76 Lê Độ", "locality": "Thanh Khê"}],
    "sources": [{"dataset": "meta", "license": "CDLA-Permissive-2.0"}]}}

def test_overture_feature():
    [r] = overture_source.parse([FEATURE])
    assert (r.source_id, r.category, r.confidence, r.closed) == ("abc", "Coffee shop", 0.4, True)
    assert (r.lat, r.lng, r.address, r.websites) == (16.06, 108.22, "76 Lê Độ, Thanh Khê", ())

def test_overture_drops_nameless_and_outside_areas():
    assert overture_source.parse([{**FEATURE, "properties": {**FEATURE["properties"], "names": None}}]) == []
    far = {**FEATURE, "geometry": {"type": "Point", "coordinates": [105.8, 21.0]}}
    assert overture_source.parse([far]) == []

def test_foursquare_row():
    [r] = foursquare_source.parse([{"fsq_place_id": "f1", "name": "A", "latitude": 16.06, "longitude": 108.22,
        "tel": "0905123456", "date_closed": "2026-01-01", "fsq_category_labels": []}])
    assert (r.source_id, r.closed, r.license) == ("f1", True, "Apache-2.0")

def test_missing_foursquare_export_is_empty(tmp_path):
    assert foursquare_source.load(tmp_path / "none.jsonl") == []
```

- [ ] **Step 3: Run `pytest tests/test_pipeline_open_sources.py -v`** Expected: FAIL.
- [ ] **Step 4: Implement.** `overture_source.fetch` runs the CLI once per area with `subprocess.run(..., check=True)`, reads the file line by line (strip a leading record separator), removes duplicates by id. Foursquare has no downloader in this plan: access needs your own token and is unverified.
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit** `feat: read Overture and Foursquare places`

### Task 5: Collect script

**Files:**
- Create: `app/places/pipeline/store.py`, `scripts/collect_places.py`
- Test: `tests/test_pipeline_store.py`

**Interfaces:**
- Consumes: the three adapters
- Produces: `store.write_records(path: Path, records: list[Record], force: bool = False) -> None` (raises `store.ShrunkError`), `store.read_records(path: Path) -> list[Record]` (missing file returns `[]`); files `data/places/raw/{osm,overture,foursquare}.jsonl`

- [ ] **Step 1: Write the failing tests**

```python
def rec(i): return Record("osm", str(i), "A", 16.0, 108.2, "ODbL")

def test_refuses_to_replace_with_under_half(tmp_path):
    path = tmp_path / "osm.jsonl"
    write_records(path, [rec(i) for i in range(10)])
    with pytest.raises(ShrunkError):
        write_records(path, [rec(1)])
    assert len(read_records(path)) == 10
    write_records(path, [rec(1)], force=True)
    assert len(read_records(path)) == 1

def test_empty_result_never_creates_a_file(tmp_path):
    with pytest.raises(ShrunkError):
        write_records(tmp_path / "osm.jsonl", [])
    assert not (tmp_path / "osm.jsonl").exists()
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_store.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement.** Write UTF-8 to a `.tmp` file, then `os.replace`. Script flags: `--source osm|overture|foursquare` (repeatable, default all), `--foursquare-file PATH` (default `data/places/foursquare_export.jsonl`), `--force`. One source failing is reported, the others still run, exit code 1. Foursquare with no export prints that it was skipped.
- [ ] **Step 4: Run the tests** and `.venv/Scripts/python scripts/collect_places.py --help`. Expected: PASS and the usage text.
- [ ] **Step 5: Commit** `feat: add the collect script`

### Task 6: Matching and clustering

**Files:**
- Create: `app/places/pipeline/match.py`
- Test: `tests/test_pipeline_match.py`

**Interfaces:**
- Consumes: `Record`, `normalize_name`, `categories.group`
- Produces: `distance_m(a: Record, b: Record) -> float`, `same_place(a: Record, b: Record) -> bool`, `cluster(records: list[Record]) -> list[list[Record]]`

Constants: `SAME_NAME_M = 100`, `SIMILAR_NAME_M = 50`, `SIMILARITY = 0.85`, `PHONE_M = 200`.

- [ ] **Step 1: Write the failing tests**

```python
def rec(name, lat=16.0600, source="osm", sid="1", category="Restaurant", phones=()):
    return Record(source, sid, name, lat, 108.22, "x", category=category, phones=phones)

def test_same_name_nearby_matches():
    assert same_place(rec("Quán Bé Ni"), rec("Bé Ni", lat=16.0605, source="overture"))

def test_chain_branches_stay_apart():
    assert not same_place(rec("Highlands Coffee"), rec("Highlands Coffee", lat=16.0627))

def test_numbered_name_is_another_place():
    assert not same_place(rec("Bé Ni"), rec("Bé Ni 2", lat=16.0601))

def test_cafe_and_hotel_with_one_name_stay_apart():
    assert not same_place(rec("An", category="Coffee shop"), rec("An", category="Hotel"))

def test_shared_phone_matches_different_spelling():
    assert same_place(rec("Ni Seafood", phones=("84905123456",)), rec("Hải sản Bé Ni", lat=16.0610, phones=("84905123456",)))

def test_clusters_do_not_chain_and_ignore_input_order():
    a, b, c = rec("A", sid="1"), rec("A", lat=16.0608, sid="2"), rec("A", lat=16.0616, sid="3")
    assert [[r.source_id for r in g] for g in cluster([c, b, a])] == [["1", "2"], ["3"]]
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_match.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement.** Haversine; `difflib.SequenceMatcher` for similarity. `cluster` sorts by (source rank osm, overture, foursquare; source_id), and each record joins the first cluster whose first member it matches, otherwise starts one. Look up candidates through a grid of 0.003° cells and its eight neighbours.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: match duplicate places across sources`

### Task 7: Merge and publish rule

**Files:**
- Create: `app/places/pipeline/merge.py`
- Test: `tests/test_pipeline_merge.py`

**Interfaces:**
- Consumes: `cluster` output
- Produces: `merge(group: list[Record]) -> dict` with keys `place_id, name, name_vi, category, address, lat, lng, phones, websites, socials, opening_hours, description, confidence, sources` (list of `[source, source_id]`), `is_published`

- [ ] **Step 1: Write the failing tests**

```python
def rec(source, **kw):
    base = dict(source_id="1", name=source, lat=16.0, lng=108.2, license="x", category="Restaurant")
    return Record(source=source, **{**base, **kw})

def test_osm_wins_and_gaps_are_filled():
    place = merge([rec("osm"), rec("overture", address="76 Lê Độ", phones=("84905123456",))])
    assert (place["place_id"], place["name"], place["address"]) == ("osm_1", "osm", "76 Lê Độ")
    assert place["phones"] == ["84905123456"] and place["is_published"]

def test_publish_rule():
    assert not merge([rec("overture", confidence=0.4)])["is_published"]
    assert merge([rec("overture", confidence=0.5)])["is_published"]
    assert merge([rec("overture", confidence=0.4), rec("foursquare")])["is_published"]
    assert not merge([rec("osm", category=None)])["is_published"]
    assert not merge([rec("osm"), rec("overture", closed=True)])["is_published"]
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_merge.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement.** Single values: first non-empty in the group order. Lists: union keeping order. `confidence`: the maximum. `place_id` prefix by source of the first record.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: merge matched places`

### Task 8: Coverage report and merge script

**Files:**
- Create: `app/places/pipeline/report.py`, `scripts/merge_places.py`
- Test: `tests/test_pipeline_report.py`

**Interfaces:**
- Consumes: `read_records`, `cluster`, `merge`
- Produces: `build_report(records: list[Record], places: list[dict], checklist: list[str]) -> dict` with keys `records_by_source, places, published, by_category, overlap, estimate, unmapped, website, checklist, cells`; files `data/places/places.jsonl`, `data/places/report.json`

- [ ] **Step 1: Write the failing tests**

```python
def test_estimate_and_overlap():
    places = [{"sources": [["osm", "1"], ["overture", "a"]], "category": "Hotel", "is_published": True,
               "name": "Sea Hotel", "websites": [], "lat": 16.06, "lng": 108.22},
              {"sources": [["overture", "b"]], "category": None, "is_published": False,
               "name": "X", "websites": ["https://x.vn"], "lat": 16.06, "lng": 108.22}]
    report = build_report([], places, ["Sea", "Cầu Rồng"])
    assert report["overlap"]["osm+overture"] == 1
    assert report["estimate"] == 2  # (1+1)(2+1)/(1+1)-1
    assert report["checklist"] == {"found": 1, "total": 2, "missing": ["Cầu Rồng"]}

def test_no_overlap_gives_no_estimate():
    assert build_report([], [], [])["estimate"] is None

def test_unmapped_raw_categories_are_counted():
    r = Record("overture", "a", "A", 16.0, 108.2, "x", raw_category="home_service")
    assert build_report([r], [], [])["unmapped"] == {"overture:home_service": 1}
```

- [ ] **Step 2: Run `pytest tests/test_pipeline_report.py -v`** Expected: FAIL.
- [ ] **Step 3: Implement.** Estimate is Chapman between OSM and Overture, rounded, `None` without overlap. A checklist name is found when its normalised form is inside a published place's normalised name. `website` counts published places with a website. `cells` counts places per 0.01° cell. The script reads an optional `checklist_places.txt` (one name per line), merges only records with a category into publishable places but keeps all in the output, and prints the report with a note that sources are not independent, so the estimate is only a guide.
- [ ] **Step 4: Run `pytest tests/test_pipeline_report.py -v`, then `pytest -q`.** Expected: PASS; no new failures against Task 1.
- [ ] **Step 5: Commit** `feat: report place coverage`

### Task 9: Real run, then stop

**Files:** none changed unless the report shows a mapping or matching error.

- [ ] **Step 1:** Run `.venv/Scripts/python scripts/collect_places.py` (downloads OSM and Overture data for the two areas). Expected: two files under `data/places/raw/`, Foursquare reported as skipped.
- [ ] **Step 2:** Run `.venv/Scripts/python scripts/merge_places.py`. Expected: the report is printed and written.
- [ ] **Step 3:** Spot-check 30 merged clusters and 30 near pairs left unmerged; note how many are wrong. Look at the largest `unmapped` codes.
- [ ] **Step 4:** Show the numbers to the user and **stop**. Loading the database is a separate plan that needs their approval.
