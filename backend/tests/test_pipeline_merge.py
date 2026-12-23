from app.places.pipeline.match import cluster
from app.places.pipeline.merge import merge
from app.places.pipeline.record import Record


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


def test_two_records_of_one_source_are_not_two_confirmations():
    group = [rec("overture", confidence=0.4), rec("overture", source_id="2")]
    assert not merge(group)["is_published"]


def test_lists_are_unions_in_order_and_confidence_is_the_highest():
    place = merge(
        [
            rec("overture", phones=("1", "2"), websites=("a",), confidence=0.4),
            rec("foursquare", source_id="9", phones=("2", "3"), socials=("s",), confidence=0.7),
        ]
    )
    assert place["place_id"] == "ovt_1"
    assert (place["phones"], place["websites"], place["socials"]) == (["1", "2", "3"], ["a"], ["s"])
    assert place["confidence"] == 0.7
    assert place["sources"] == [["overture", "1"], ["foursquare", "9"]]


def test_has_exactly_the_agreed_keys():
    place = merge([rec("foursquare")])
    assert list(place) == [
        "place_id", "name", "name_vi", "category", "address", "lat", "lng", "phones",
        "websites", "socials", "opening_hours", "description", "confidence", "sources",
        "is_published",
    ]
    assert place["place_id"] == "fsq_1"
    assert place["confidence"] is None and place["address"] is None


def test_uncategorised_records_do_not_vouch_for_a_place():
    osm = rec("osm", name="Sea", category=None)
    hotel = rec("overture", name="Sea", category="Hotel", confidence=0.2)
    [group] = cluster([osm, hotel])
    assert not merge(group)["is_published"]


def test_lone_categorised_osm_record_is_published():
    assert merge([rec("osm")])["is_published"]
