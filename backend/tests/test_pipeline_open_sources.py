import json
import subprocess
from pathlib import Path

import pytest

from app.places.pipeline import foursquare_source, overture_source
from app.places.pipeline.areas import AREAS

FEATURE = {"geometry": {"type": "Point", "coordinates": [108.22, 16.06]}, "properties": {
    "id": "abc", "names": {"primary": "A"}, "taxonomy": {"hierarchy": ["food_and_drink", "coffee_shop"]},
    "basic_category": "coffee_shop", "confidence": 0.4, "operating_status": "permanently_closed",
    "phones": ["+84905123456"], "websites": None, "addresses": [{"freeform": "76 Lê Độ", "locality": "Thanh Khê"}],
    "sources": [{"dataset": "meta", "license": "CDLA-Permissive-2.0"}]}}

# As the CLI writes it: the id beside the properties, and empty properties left out
CLI_FEATURE = {"id": "xyz", "type": "Feature", "geometry": {"type": "Point", "coordinates": [108.22, 16.06]},
               "properties": {"names": {"primary": "B"}}}


def test_overture_feature():
    [r] = overture_source.parse([FEATURE])
    assert (r.source_id, r.category, r.confidence, r.closed) == ("abc", "Coffee shop", 0.4, True)
    assert (r.lat, r.lng, r.address, r.websites) == (16.06, 108.22, "76 Lê Độ, Thanh Khê", ())
    assert (r.source, r.raw_category, r.phones) == ("overture", "coffee_shop", ("84905123456",))
    assert r.license == "CDLA-Permissive-2.0"


def test_overture_feature_as_the_cli_writes_it():
    [r] = overture_source.parse([CLI_FEATURE])
    assert (r.source_id, r.name, r.raw_category, r.category) == ("xyz", "B", "", None)
    assert (r.address, r.phones, r.confidence, r.closed) == (None, (), None, False)
    assert r.license == "CDLA-Permissive-2.0"


def test_overture_keeps_every_license_and_falls_back_to_the_hierarchy():
    properties = {**FEATURE["properties"], "basic_category": None, "sources": [
        {"dataset": "Foursquare", "license": "Apache-2.0"},
        {"dataset": "Overture", "license": "CDLA-Permissive-2.0"},
        {"dataset": "meta", "license": "CDLA-Permissive-2.0"}]}
    [r] = overture_source.parse([{**FEATURE, "properties": properties}])
    assert r.license == "Apache-2.0, CDLA-Permissive-2.0"
    assert r.raw_category == "coffee_shop"


def test_overture_drops_nameless_and_outside_areas():
    assert overture_source.parse([{**FEATURE, "properties": {**FEATURE["properties"], "names": None}}]) == []
    far = {**FEATURE, "geometry": {"type": "Point", "coordinates": [105.8, 21.0]}}
    assert overture_source.parse([far]) == []


def test_fetch_downloads_each_area_once_per_place(tmp_path, monkeypatch):
    commands = []

    def run(command, check):
        assert check
        commands.append(command)
        output = Path(command[command.index("-o") + 1])
        line = "\x1e" + json.dumps(CLI_FEATURE, ensure_ascii=False) + "\n"
        output.write_text(line + "\n", encoding="utf-8")

    monkeypatch.setattr(subprocess, "run", run)
    records = overture_source.fetch(tmp_path / "work")

    assert [r.source_id for r in records] == ["xyz"]
    assert len(commands) == len(AREAS)
    south, west, north, east = AREAS["da_nang"]
    assert f"--bbox={west},{south},{east},{north}" in commands[0]
    assert {"download", "geojsonseq", "--type=place"} <= set(commands[0])


def test_fetch_never_reads_a_file_left_by_an_earlier_run(tmp_path, monkeypatch):
    # The CLI exits 0 without writing anything when it finds no data to read
    for name in AREAS:
        (tmp_path / f"overture_{name}.geojsonseq").write_text(json.dumps(CLI_FEATURE), encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", lambda command, check: None)
    with pytest.raises(FileNotFoundError):
        overture_source.fetch(tmp_path)


def test_foursquare_row():
    [r] = foursquare_source.parse([{"fsq_place_id": "f1", "name": "A", "latitude": 16.06, "longitude": 108.22,
        "tel": "0905123456", "date_closed": "2026-01-01", "fsq_category_labels": []}])
    assert (r.source_id, r.closed, r.license) == ("f1", True, "Apache-2.0")
    assert (r.source, r.phones, r.raw_category, r.address) == ("foursquare", ("84905123456",), "", None)


def test_foursquare_details():
    label = "Dining and Drinking > Cafe, Coffee, and Tea House > Coffee Shop"
    [r] = foursquare_source.parse([{"fsq_place_id": "f2", "name": "A", "latitude": 16.06, "longitude": 108.22,
        "fsq_category_labels": [label], "address": "76 Lê Độ", "locality": "Thanh Khê",
        "website": "https://a.vn", "facebook_id": 123, "instagram": "a.cafe"}])
    assert (r.category, r.raw_category, r.closed) == ("Coffee shop", label, False)
    assert (r.address, r.websites) == ("76 Lê Độ, Thanh Khê", ("https://a.vn",))
    assert r.socials == ("https://www.facebook.com/123", "https://www.instagram.com/a.cafe")


def test_foursquare_drops_nameless_unplaced_and_outside_areas():
    row = {"fsq_place_id": "f1", "name": "A", "latitude": 16.06, "longitude": 108.22}
    bad = [{**row, "name": None}, {**row, "latitude": None}, {**row, "latitude": 21.0}]
    assert foursquare_source.parse(bad) == []


def test_foursquare_export_is_read_line_by_line(tmp_path):
    path = tmp_path / "export.jsonl"
    row = {"fsq_place_id": "f1", "name": "Chợ Hàn", "latitude": 16.06, "longitude": 108.22}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n\n", encoding="utf-8")
    assert [r.name for r in foursquare_source.load(path)] == ["Chợ Hàn"]


def test_missing_foursquare_export_is_empty(tmp_path):
    assert foursquare_source.load(tmp_path / "none.jsonl") == []


def test_overture_reads_the_vietnamese_name():
    names = {"primary": "A", "common": [["en", "A"], ["vi", "Á"]]}
    [r] = overture_source.parse([{**FEATURE, "properties": {**FEATURE["properties"], "names": names}}])
    assert r.name_vi == "Á"


def writing(*features):
    """A stand-in for the CLI that writes the features to the output file."""
    def run(command, check):
        output = Path(command[command.index("-o") + 1])
        output.write_text("".join(json.dumps(f) + "\n" for f in features), encoding="utf-8")

    return run


def test_overture_fetch_refuses_an_area_without_records(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", writing())
    with pytest.raises(ValueError, match="no records for da_nang"):
        overture_source.fetch(tmp_path)


def test_overture_fetch_prints_the_count_of_each_area(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", writing(CLI_FEATURE))
    overture_source.fetch(tmp_path)
    out = capsys.readouterr().out
    assert "da_nang: 1 records" in out
    assert "hoi_an: 1 records" in out


def test_foursquare_export_may_start_with_a_byte_order_mark(tmp_path):
    path = tmp_path / "export.jsonl"
    row = {"fsq_place_id": "f1", "name": "A", "latitude": 16.06, "longitude": 108.22}
    path.write_text(json.dumps(row), encoding="utf-8-sig")
    assert [r.source_id for r in foursquare_source.load(path)] == ["f1"]
