import pytest

from app.mcp.tools import graph_tool


def row(**values):
    base = {
        "place_id": "osm_node_1",
        "name": "Cộng",
        "category": "Coffee shop",
        "lat": 16.06,
        "lng": 108.22,
        "distance_km": 0.4,
        "rating": None,
        "address": None,
        "raw_data": {},
    }
    return {**base, **values}


class FakeDatabase:
    """Stands in for graph_tool._fetch and records what was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    async def __call__(self, sql, params):
        self.calls.append((sql, params))
        return self.answers.pop(0) if self.answers else []


@pytest.fixture
def database(monkeypatch):
    def install(*answers):
        fake = FakeDatabase(*answers)
        monkeypatch.setattr(graph_tool, "_fetch", fake)
        return fake

    return install


async def test_place_without_rating_stays_none(database):
    database([row(raw_data={"description": "Quiet"})])
    [place] = await graph_tool.find_nearby_places(16.06, 108.22)
    assert place.rating is None
    assert place.description == "Quiet"


@pytest.mark.parametrize("word", ["cafe", "coffee", "cà phê"])
async def test_cafe_words_search_coffee_shops(database, word):
    fake = database([])
    await graph_tool.find_nearby_places(16.06, 108.22, category=word)
    assert fake.calls[0][1]["category"] == "%coffee%"


async def test_no_category_means_no_category_filter(database):
    fake = database([])
    await graph_tool.find_nearby_places(16.06, 108.22, max_distance_km=2)
    sql, params = fake.calls[0]
    assert "category" not in params and ":category" not in sql
    assert params["meters"] == 2000


async def test_exact_name_wins_over_geocoding(database, monkeypatch):
    database([row()])

    async def never(*_):
        raise AssertionError("should not geocode")

    monkeypatch.setattr(graph_tool, "geocode_location", never)
    assert await graph_tool.get_location_coordinates("Cộng") == (16.06, 108.22)


async def test_landmark_is_geocoded_before_partial_name_match(database, monkeypatch):
    fake = database([], [row()])

    async def dragon_bridge(*_):
        return (16.0611, 108.2275)

    monkeypatch.setattr(graph_tool, "geocode_location", dragon_bridge)
    assert await graph_tool.get_location_coordinates("Cầu Rồng") == (16.0611, 108.2275)
    assert len(fake.calls) == 1


async def test_partial_name_is_the_last_resort(database, monkeypatch):
    # no sight and no place with exactly this name
    fake = database([], [], [row()])

    async def nothing(*_):
        return None

    monkeypatch.setattr(graph_tool, "geocode_location", nothing)
    assert await graph_tool.get_location_coordinates("100%_Coffee") == (16.06, 108.22)
    assert fake.calls[2][1]["pattern"] == "%100\\%\\_Coffee%"


async def test_details_of_unknown_place_is_none(database):
    database([])
    assert await graph_tool.get_place_details("osm_node_404") is None
