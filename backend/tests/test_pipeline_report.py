import json

from app.places.pipeline.record import Record
from app.places.pipeline.report import build_report
from app.places.pipeline.store import write_records
from scripts import merge_places


def place(name, sources=(("osm", "1"),), published=True, **fields):
    return {"name": name, "sources": [list(s) for s in sources], "category": "Cafe",
            "is_published": published, "websites": [], "lat": 16.06, "lng": 108.22, **fields}


def test_estimate_and_overlap():
    places = [{"sources": [["osm", "1"], ["overture", "a"]], "category": "Hotel", "is_published": True,
               "name": "Sea Hotel", "websites": [], "lat": 16.06, "lng": 108.22},
              {"sources": [["overture", "b"]], "category": None, "is_published": False,
               "name": "X", "websites": ["https://x.vn"], "lat": 16.06, "lng": 108.22}]
    report = build_report([], places, ["Sea", "Cầu Rồng"])
    assert report["overlap"]["osm+overture"] == 1
    assert report["estimate"] == 1  # (1+1)(1+1)/(1+1)-1
    assert report["overlap"] == {"osm+overture": 1}
    assert report["checklist"] == {"found": 1, "total": 2, "missing": ["Cầu Rồng"]}


def test_no_overlap_gives_no_estimate():
    assert build_report([], [], [])["estimate"] is None


def test_unmapped_raw_categories_are_counted():
    r = Record("overture", "a", "A", 16.0, 108.2, "x", raw_category="home_service")
    assert build_report([r], [], [])["unmapped"] == {"overture:home_service": 1}


def test_checklist_matches_whole_words_of_published_places_only():
    places = [place("Seaside Bar"), place("Cầu Rồng", published=False),
              place("Chợ Hàn Market")]
    report = build_report([], places, ["Sea", "Cầu Rồng", "Chợ Hàn", "Hàn Mark", "!!"])
    assert report["checklist"] == {"found": 1, "total": 4,
                                   "missing": ["Sea", "Cầu Rồng", "Hàn Mark"]}


def test_counts():
    places = [place("A", websites=["https://a.vn"]),
              place("B", published=False, category=None, websites=["https://b.vn"], lat=16.0712)]
    report = build_report([Record("osm", "1", "A", 16.06, 108.22, "x", category="Cafe")], places, [])
    assert report["records_by_source"] == {"osm": 1}
    assert (report["places"], report["published"], report["website"]) == (2, 1, 1)
    assert report["by_category"] == {"Cafe": 1, "none": 1}
    assert report["cells"] == {"16.06,108.22": 1}
    assert report["unmapped"] == {}


def test_script_writes_places_and_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(merge_places, "DATA_DIR", tmp_path)
    write_records(tmp_path / "raw" / "osm.jsonl",
                  [Record("osm", "1", "Cầu Rồng", 16.06, 108.22, "ODbL", category="Attraction")])
    write_records(tmp_path / "raw" / "overture.jsonl",
                  [Record("overture", "a", "Shed", 16.07, 108.22, "x", raw_category="shed")])
    (tmp_path / "checklist_places.txt").write_text("Cầu Rồng\n\n", encoding="utf-8-sig")

    assert merge_places.main() == 0

    lines = (tmp_path / "places.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["is_published"] for line in lines] == [True, False]
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["checklist"] == {"found": 1, "total": 1, "missing": []}
    out = capsys.readouterr().out
    assert "not independent" in out
    assert "foursquare: no records" in out


def test_script_keeps_old_output_when_there_is_nothing_to_merge(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_places, "DATA_DIR", tmp_path)
    (tmp_path / "places.jsonl").write_text("old\n", encoding="utf-8")
    assert merge_places.main() == 1
    assert (tmp_path / "places.jsonl").read_text(encoding="utf-8") == "old\n"


def test_checklist_keeps_town_names():
    places = [place("Bảo tàng Chăm"), place("Chợ Hàn")]
    wanted = ["Bảo tàng Đà Nẵng", "Chợ Hội An"]
    assert build_report([], places, wanted)["checklist"] == {
        "found": 0, "total": 2, "missing": wanted}


def test_checklist_reads_danang_and_da_nang_alike():
    places = [place("Danang Museum"), place("Nhà hàng Chợ Hội An")]
    report = build_report([], places, ["Đà Nẵng Museum", "Chợ Hội An"])
    assert report["checklist"]["missing"] == []


def test_uncategorised_records_do_not_move_the_coverage_numbers():
    both = (("osm", "1"), ("overture", "a"))
    noise = [place("X", sources=(("overture", str(i)),), category=None, published=False, lat=16.08)
             for i in range(50)]
    report = build_report([], [place("A", sources=both), *noise], [])
    assert report["overlap"] == {"osm+overture": 1}
    assert report["estimate"] == 1
    assert report["cells"] == {"16.06,108.22": 1}
    assert (report["places"], report["by_category"]) == (51, {"none": 50, "Cafe": 1})
