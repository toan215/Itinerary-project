from urllib.parse import parse_qs

import httpx
import pytest

from app.places.pipeline import osm_source
from app.places.pipeline.areas import AREAS
from app.places.pipeline.osm_source import build_query, fetch, parse

NODE = {"type": "node", "id": 7, "lat": 16.06, "lon": 108.22,
        "tags": {"name": "A", "amenity": "cafe", "phone": "0905123456;0905000111"}}


def client_answering(*responses):
    """A client that hands out the given responses in turn and remembers the requests."""
    queue, requests = list(responses), []

    def handler(request):
        requests.append(request)
        return queue.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler)), requests


def ok(*elements):
    return httpx.Response(200, json={"elements": list(elements)})


@pytest.fixture
def waits(monkeypatch):
    seconds = []
    monkeypatch.setattr(osm_source.time, "sleep", seconds.append)
    return seconds


def test_node_becomes_a_record():
    [record] = parse({"elements": [NODE]})
    assert (record.source_id, record.category, record.license) == ("node_7", "Coffee shop", "ODbL")
    assert record.phones == ("84905123456", "84905000111")
    assert (record.source, record.name, record.raw_category) == ("osm", "A", "amenity=cafe")
    assert (record.lat, record.lng) == (16.06, 108.22)


def test_way_uses_its_center_and_keeps_the_details():
    [record] = parse({"elements": [{
        "type": "way", "id": 9, "center": {"lat": 16.0, "lon": 108.2},
        "tags": {
            "name:vi": "Chợ Hàn", "amenity": "marketplace",
            "addr:housenumber": "119", "addr:street": "Trần Phú",
            "contact:phone": "0905 123 456, +84 905 123 456 / 123",
            "website": "https://a.vn/x,y; https://b.vn", "contact:facebook": "https://facebook.com/a",
            "opening_hours": "Mo-Su 06:00-19:00", "description": "market", "description:vi": "chợ",
        },
    }]})
    assert (record.source_id, record.name, record.name_vi) == ("way_9", "Chợ Hàn", "Chợ Hàn")
    assert (record.lat, record.lng, record.category) == (16.0, 108.2, "Market")
    assert record.address == "119 Trần Phú"
    assert record.phones == ("84905123456",)
    assert record.websites == ("https://a.vn/x,y", "https://b.vn")
    assert record.socials == ("https://facebook.com/a",)
    assert (record.opening_hours, record.description) == ("Mo-Su 06:00-19:00", "chợ")


def test_raw_category_is_the_tag_that_gave_the_category():
    element = {**NODE, "tags": {"name": "A", "amenity": "bank", "tourism": "museum"}}
    [record] = parse({"elements": [element]})
    assert (record.raw_category, record.category) == ("tourism=museum", "Museum")


def test_unlisted_kind_is_kept_without_a_category():
    [record] = parse({"elements": [{**NODE, "tags": {"name": "A", "shop": "car_repair"}}]})
    assert (record.raw_category, record.category) == ("shop=car_repair", None)


def test_unnamed_or_unplaced_elements_are_skipped():
    assert parse({"elements": [{"type": "node", "id": 1, "tags": {"amenity": "cafe"}}]}) == []
    assert parse({"elements": [{"type": "node", "id": 1, "lat": 16.0, "lon": 108.2,
                                "tags": {"amenity": "cafe"}}]}) == []


def test_partial_answer_is_an_error():
    with pytest.raises(ValueError, match="remark"):
        parse({"elements": [NODE], "remark": "runtime error: Query timed out"})


def test_query_covers_every_kind_by_name_in_the_box():
    query = build_query((1.0, 2.0, 3.0, 4.0))
    assert "[bbox:1.0,2.0,3.0,4.0]" in query
    for selector in ('"amenity"', '"tourism"', '"shop"', '"historic"', '"leisure"',
                     '"natural"="beach"', '"aeroway"="aerodrome"'):
        assert f'nwr[{selector}]["name"];' in query
    assert query.rstrip().endswith("out tags center;")


def test_fetch_asks_for_both_areas_and_drops_duplicates():
    other = {**NODE, "id": 8}
    client, requests = client_answering(ok(NODE), ok(NODE, other))
    assert [r.source_id for r in fetch(client)] == ["node_7", "node_8"]
    asked = [parse_qs(r.content.decode())["data"][0] for r in requests]
    assert asked == [build_query(bbox) for bbox in AREAS.values()]
    assert requests[0].headers["User-Agent"] == "LocalMate-import/0.3"
    assert requests[0].extensions["timeout"]["read"] == 180.0


def test_fetch_retries_a_busy_server(waits):
    client, _ = client_answering(
        httpx.Response(429), httpx.Response(502), httpx.Response(504), ok(NODE), ok(NODE)
    )
    assert len(fetch(client)) == 1
    assert waits == [10, 20, 40]


def test_fetch_gives_up_after_five_retries(waits):
    client, requests = client_answering(*[httpx.Response(504) for _ in range(6)])
    with pytest.raises(httpx.HTTPStatusError):
        fetch(client)
    assert (len(requests), waits) == (6, [10, 20, 40, 80, 160])


def test_fetch_does_not_retry_other_errors(waits):
    client, requests = client_answering(httpx.Response(400))
    with pytest.raises(httpx.HTTPStatusError):
        fetch(client)
    assert (len(requests), waits) == (1, [])


def test_elements_outside_the_areas_are_dropped():
    assert parse({"elements": [{**NODE, "lat": 21.0, "lon": 105.8}]}) == []


def test_fetch_refuses_an_area_without_records():
    client, _ = client_answering(ok(NODE), ok())
    with pytest.raises(ValueError, match="no records for hoi_an"):
        fetch(client)


def test_fetch_prints_the_count_of_each_area(capsys):
    client, _ = client_answering(ok(NODE), ok(NODE, {**NODE, "id": 8}))
    fetch(client)
    out = capsys.readouterr().out
    assert "da_nang: 1 records" in out
    assert "hoi_an: 2 records" in out
