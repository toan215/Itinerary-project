from app.places.osm import (
    OVERPASS_QUERY,
    build_source_text,
    content_hash,
    element_to_place,
    needs_embedding,
    normalize_category,
    to_category,
)


def node(**tags):
    return {"type": "node", "id": 7, "lat": 16.06, "lon": 108.22, "tags": tags}


def test_cafe_is_stored_as_coffee_shop():
    assert to_category({"amenity": "cafe"}) == "Coffee shop"


def test_restaurant_category_follows_cuisine():
    assert to_category({"amenity": "restaurant", "cuisine": "seafood"}) == "Seafood restaurant"
    assert to_category({"amenity": "restaurant", "cuisine": "sushi;ramen"}) == "Japanese restaurant"
    assert to_category({"amenity": "restaurant"}) == "Restaurant"


def test_unknown_kind_has_no_category():
    assert to_category({"shop": "clothes"}) is None


def test_node_becomes_a_place():
    place = element_to_place(node(amenity="cafe", name="Cộng Cà Phê", cuisine="coffee_shop"))
    assert place["place_id"] == "osm_node_7"
    assert place["name"] == "Cộng Cà Phê"
    assert place["category"] == "Coffee shop"
    assert (place["lat"], place["lng"]) == (16.06, 108.22)
    assert place["raw_data"]["source"] == "openstreetmap"
    assert "rating" not in place


def test_way_uses_its_center():
    element = {
        "type": "way",
        "id": 9,
        "center": {"lat": 16.1, "lon": 108.3},
        "tags": {"tourism": "hotel", "name": "Sea View"},
    }
    place = element_to_place(element)
    assert place["place_id"] == "osm_way_9"
    assert (place["lat"], place["lng"]) == (16.1, 108.3)


def test_unusable_elements_are_skipped():
    assert element_to_place(node(amenity="cafe")) is None
    assert element_to_place({"type": "way", "id": 1, "tags": {"amenity": "cafe", "name": "X"}}) is None
    assert element_to_place(node(shop="clothes", name="X")) is None


def test_vietnamese_and_english_words_map_to_the_stored_category():
    for word in ["cafe", "Coffee", "cà phê", "coffee shop"]:
        assert normalize_category(word) == "coffee"
    assert normalize_category("gym") == "fitness"
    assert normalize_category("khách sạn") == "hotel"
    assert normalize_category("museum") == "museum"


def test_only_new_or_changed_places_need_an_embedding():
    places = [
        element_to_place(node(amenity="cafe", name="Same")),
        {**element_to_place(node(amenity="cafe", name="Changed")), "place_id": "osm_node_8"},
        {**element_to_place(node(amenity="cafe", name="New")), "place_id": "osm_node_9"},
    ]
    existing = {
        "osm_node_7": content_hash(build_source_text(places[0])),
        "osm_node_8": content_hash("old text"),
    }
    assert [p["place_id"] for p in needs_embedding(places, existing)] == ["osm_node_8", "osm_node_9"]


def test_query_covers_the_city_and_ba_na():
    assert "15.92,107.95,16.20,108.35" in OVERPASS_QUERY
