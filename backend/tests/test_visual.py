from types import SimpleNamespace

import pytest

from app.mcp.tools import visual_tool
from app.mcp.tools.text_tool import TextSearchResult
from app.shared.integrations import embedding_client as embedding_module

OWN = "https://project.supabase.co/storage/v1/object/public/image/anonymous/a.jpg"


@pytest.mark.parametrize(
    "url",
    [
        "http://project.supabase.co/storage/v1/object/public/image/a.jpg",
        "https://evil.example.com/storage/v1/object/public/image/a.jpg",
        "https://project.supabase.co.evil.example.com/storage/v1/object/public/a.jpg",
        "https://project.supabase.co@169.254.169.254/storage/v1/object/public/a.jpg",
        "http://169.254.169.254/latest/meta-data/",
        "https://project.supabase.co/storage/v1/object/public/../../../auth/v1/admin/users",
        "https://project.supabase.co/storage/v1/object/public/%2e%2e/%2e%2e/auth",
        "https://project.supabase.co/rest/v1/profiles",
        "file:///etc/passwd",
        "",
    ],
)
def test_addresses_outside_our_storage_are_refused(url):
    assert not visual_tool.is_allowed_image_url(url)


def test_our_own_storage_is_accepted():
    assert visual_tool.is_allowed_image_url(OWN)


async def test_refused_address_is_never_fetched(monkeypatch):
    async def never(*_):
        raise AssertionError("must not fetch or describe")

    monkeypatch.setattr(visual_tool, "fetch_image", never)
    monkeypatch.setattr(visual_tool, "describe_image", never)
    assert await visual_tool.retrieve_similar_visuals(None, image_url="http://127.0.0.1/x.jpg") == []


async def test_photo_is_described_then_searched_as_text(monkeypatch):
    seen = {}

    async def describe(image_bytes, mime_type):
        seen["mime"] = mime_type
        return "quán cà phê ven biển"

    async def search(db, query, limit, threshold):
        seen["query"] = query
        return [
            TextSearchResult(
                place_id="osm_node_1", name="Cộng", category="Coffee shop", rating=None, similarity=0.71
            )
        ]

    monkeypatch.setattr(visual_tool, "describe_image", describe)
    monkeypatch.setattr(visual_tool, "retrieve_context_text", search)

    [result] = await visual_tool.retrieve_similar_visuals(None, image_bytes=b"\x89PNG\r\n\x1a\n....")

    assert seen == {"mime": "image/png", "query": "quán cà phê ven biển"}
    assert (result.place_id, result.rating, result.similarity) == ("osm_node_1", None, 0.71)


async def test_file_that_is_not_an_image_gives_no_results(monkeypatch):
    async def never(*_):
        raise AssertionError("must not describe")

    monkeypatch.setattr(visual_tool, "describe_image", never)
    assert await visual_tool.retrieve_similar_visuals(None, image_bytes=b"hello") == []


async def test_each_text_gets_its_own_embedding(monkeypatch):
    seen = {}

    async def embed_content(model, contents, config):
        seen.update(model=model, contents=contents, config=config)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0]) for _ in contents])

    fake = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(embed_content=embed_content)))
    monkeypatch.setattr(embedding_module, "client", fake)

    assert len(await embedding_module.embedding_client.embed_texts(["a", "b"])) == 2
    # gemini-embedding-2 merges inputs into one vector unless each is its own Content
    assert [c.parts[0].text for c in seen["contents"]] == ["a", "b"]
    assert seen["model"] == "gemini-embedding-2"
    assert seen["config"].output_dimensionality == 768

    await embedding_module.embedding_client.embed_text("cafe gần biển")
    assert seen["contents"][0].parts[0].text == "task: search result | query: cafe gần biển"
