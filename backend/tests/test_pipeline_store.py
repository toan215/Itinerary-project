import sys

import pytest

from app.places.pipeline import foursquare_source, osm_source, overture_source
from app.places.pipeline.record import Record
from app.places.pipeline.store import ShrunkError, read_records, write_records
from scripts import collect_places


def rec(i):
    return Record("osm", str(i), "A", 16.0, 108.2, "ODbL")


def test_refuses_to_replace_with_under_half(tmp_path):
    path = tmp_path / "osm.jsonl"
    write_records(path, [rec(i) for i in range(10)])
    with pytest.raises(ShrunkError):
        write_records(path, [rec(1)])
    assert len(read_records(path)) == 10
    write_records(path, [rec(1)], force=True)
    assert len(read_records(path)) == 1


def test_exactly_half_is_accepted(tmp_path):
    path = tmp_path / "osm.jsonl"
    write_records(path, [rec(i) for i in range(10)])
    write_records(path, [rec(i) for i in range(5)])
    assert len(read_records(path)) == 5


@pytest.mark.parametrize("force", [False, True])
def test_empty_result_never_creates_a_file(tmp_path, force):
    with pytest.raises(ShrunkError):
        write_records(tmp_path / "osm.jsonl", [], force=force)
    assert not (tmp_path / "osm.jsonl").exists()


def test_round_trip_keeps_text_and_tuples(tmp_path):
    path = tmp_path / "raw" / "osm.jsonl"
    record = Record("osm", "1", "Bé Ni", 16.0, 108.2, "ODbL",
                    phones=("+84905123456",), description="một\u2028hai")
    write_records(path, [record])
    assert read_records(path) == [record]
    assert "Bé Ni" in path.read_text(encoding="utf-8")
    assert list(path.parent.iterdir()) == [path]


def test_force_replaces_an_unreadable_file(tmp_path):
    path = tmp_path / "osm.jsonl"
    path.write_text("not json\n", encoding="utf-8")
    write_records(path, [rec(1)], force=True)
    assert read_records(path) == [rec(1)]


def test_missing_file_reads_as_empty(tmp_path):
    assert read_records(tmp_path / "none.jsonl") == []


def run(monkeypatch, tmp_path, *args):
    monkeypatch.setattr(collect_places, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["collect_places.py", *args])
    return collect_places.main()


def test_one_failing_source_does_not_stop_the_others(monkeypatch, tmp_path, capsys):
    def broken(client):
        raise ValueError("Overpass remark: timed out")

    monkeypatch.setattr(osm_source, "fetch", broken)
    monkeypatch.setattr(overture_source, "fetch", lambda workdir: [rec(1)])

    assert run(monkeypatch, tmp_path) == 1

    out = capsys.readouterr().out
    assert "timed out" in out
    assert "foursquare: skipped" in out
    assert read_records(tmp_path / "raw" / "overture.jsonl") == [rec(1)]
    assert not (tmp_path / "raw" / "osm.jsonl").exists()
    assert not (tmp_path / "raw" / "foursquare.jsonl").exists()


def test_only_the_chosen_source_runs(monkeypatch, tmp_path):
    export = tmp_path / "export.jsonl"
    export.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(osm_source, "fetch", lambda client: pytest.fail("osm ran"))
    monkeypatch.setattr(foursquare_source, "load", lambda path: [rec(1)])

    code = run(monkeypatch, tmp_path, "--source", "foursquare", "--foursquare-file", str(export))

    assert code == 0
    assert read_records(tmp_path / "raw" / "foursquare.jsonl") == [rec(1)]


def test_a_named_foursquare_file_that_is_missing_is_a_failure(monkeypatch, tmp_path, capsys):
    missing = tmp_path / "typo.jsonl"

    code = run(monkeypatch, tmp_path, "--source", "foursquare", "--foursquare-file", str(missing))

    assert code == 1
    assert "foursquare: FAILED" in capsys.readouterr().out


def test_a_missing_default_foursquare_file_is_skipped(monkeypatch, tmp_path, capsys):
    assert run(monkeypatch, tmp_path, "--source", "foursquare") == 0
    assert "foursquare: skipped" in capsys.readouterr().out
