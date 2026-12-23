"""Searches show published places only; a lookup by id still finds a hidden one."""

import asyncio
from types import SimpleNamespace

import pytest

from app.mcp.tools import graph_tool, text_tool


@pytest.fixture
def queries(monkeypatch):
    seen = []

    async def fetch(sql, params):
        seen.append(" ".join(sql.split()))
        return []

    monkeypatch.setattr(graph_tool, "_fetch", fetch)
    return seen


def test_nearby_search_hides_unpublished_places(queries):
    asyncio.run(graph_tool.find_nearby_places(16.06, 108.22, category="cafe"))
    assert "AND is_published" in queries[0]


@pytest.mark.parametrize(
    "call", [graph_tool.get_nearby_by_relationship, graph_tool.get_same_category_places]
)
def test_suggestions_hide_unpublished_places_but_not_the_one_asked_about(queries, call):
    asyncio.run(call("osm_a"))
    assert "other.is_published" in queries[0]
    assert "here.is_published" not in queries[0]


def test_a_place_is_still_found_by_its_id(queries):
    asyncio.run(graph_tool.get_place_details("osm_a"))
    assert "is_published" not in queries[0]


def test_a_name_lookup_prefers_sights_over_shops_of_the_same_name(queries):
    asyncio.run(graph_tool._find_by_name("lower(name) = lower(:name)", {"name": "Chợ Hàn"}))
    assert "is_published" in queries[0]
    order = queries[0].split("ORDER BY")[1]
    assert "'Market'" in order and order.index("'Market'") < order.index("length(name)")


def _search(monkeypatch, rows, **kwargs):
    seen = {}

    async def embed_text(query):
        return [0.1, 0.2]

    async def execute(sql, params):
        seen["sql"], seen["params"] = " ".join(str(sql).split()), params
        return SimpleNamespace(fetchall=lambda: rows)

    monkeypatch.setattr(text_tool.embedding_client, "embed_text", embed_text)
    db = SimpleNamespace(execute=execute)
    return asyncio.run(text_tool.retrieve_context_text(db, "quán cà phê", **kwargs)), seen


def _row(place_id, similarity, category="Coffee shop"):
    return SimpleNamespace(
        place_id=place_id, content_type="master", source_text="", similarity=similarity,
        name=place_id, category=category, rating=None, raw_data={},
    )


def test_semantic_search_takes_only_the_closest_published_places(monkeypatch):
    _, seen = _search(monkeypatch, [], limit=20)
    assert "m.is_published" in seen["sql"]
    assert "ORDER BY e.embedding <=>" in seen["sql"] and "LIMIT :candidates" in seen["sql"]
    assert seen["params"]["candidates"] == 100


def test_semantic_search_keeps_the_boost_and_lists_a_place_once(monkeypatch):
    rows = [_row("a", 0.60, "Hotel"), _row("b", 0.50), _row("b", 0.40)]
    results, _ = _search(monkeypatch, rows, limit=5)
    assert [r.place_id for r in results] == ["b", "a"]
