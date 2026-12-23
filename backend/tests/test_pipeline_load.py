from app.places.pipeline.load import assign_ids, to_row, too_few, vanished


def _place(place_id, sources, phones=(), websites=()):
    return {
        "place_id": place_id,
        "name": "Cơm Gà A Hải",
        "name_vi": None,
        "category": "Restaurant",
        "address": None,
        "lat": 16.06,
        "lng": 108.22,
        "phones": list(phones),
        "websites": list(websites),
        "socials": [],
        "opening_hours": None,
        "description": None,
        "confidence": 0.9,
        "sources": sources,
        "is_published": True,
    }


def test_old_id_is_kept_when_the_lead_source_changes():
    places = [_place("ovt_b", [["overture", "b"], ["osm", "a"]])]
    assert assign_ids(places, {("osm", "a"): "osm_a"})[0]["place_id"] == "osm_a"


def test_a_split_place_gives_the_old_id_to_one_side_only():
    places = [
        _place("ovt_b", [["overture", "b"]]),
        _place("osm_a", [["osm", "a"], ["overture", "c"]]),
    ]
    existing = {("overture", "b"): "osm_a", ("osm", "a"): "osm_a", ("overture", "c"): "osm_a"}
    assert [p["place_id"] for p in assign_ids(places, existing)] == ["ovt_b", "osm_a"]


def test_the_losing_side_of_a_split_never_reuses_the_taken_id():
    places = [
        _place("osm_a", [["osm", "a"]]),
        _place("ovt_b", [["overture", "b"], ["overture", "c"]]),
    ]
    existing = {("osm", "a"): "osm_a", ("overture", "b"): "osm_a", ("overture", "c"): "osm_a"}
    ids = [p["place_id"] for p in assign_ids(places, existing)]
    assert ids == ["osm_a_2", "osm_a"]


def test_two_old_places_merged_keep_one_id():
    places = [_place("osm_a", [["osm", "a"], ["overture", "b"]])]
    existing = {("osm", "a"): "osm_a", ("overture", "b"): "ovt_b"}
    assert assign_ids(places, existing)[0]["place_id"] == "osm_a"
    assert vanished({"osm_a", "ovt_b"}, {"osm_a"}) == {"ovt_b"}


def test_a_load_that_lost_half_the_places_is_refused():
    assert too_few(10_000, 21_906)
    assert not too_few(21_000, 21_906)
    assert not too_few(21_906, 0)


def test_row_carries_what_the_backend_reads():
    row = to_row(_place("osm_a", [["osm", "a"]], phones=["84905000111"]))
    assert row["raw_data"]["phone"] == "84905000111"
    assert row["raw_data"]["source"] == "osm"
    assert "website" not in row["raw_data"] and "socials" not in row["raw_data"]
    assert row["is_published"] is True
