"""Turn OpenStreetMap elements into LocalMate places.

Data © OpenStreetMap contributors, available under the ODbL.
No app settings are imported here, so the import script can do a dry run without a .env file.
"""

import hashlib

# South, west, north, east: Da Nang city including Ba Na Hills
BBOX = "15.92,107.95,16.20,108.35"

OVERPASS_QUERY = f"""
[out:json][timeout:120][bbox:{BBOX}];
(
  nwr["amenity"~"^(restaurant|cafe|bar|pub|fast_food)$"]["name"];
  nwr["tourism"~"^(hotel|hostel|guest_house|attraction|museum|viewpoint)$"]["name"];
  nwr["natural"="beach"]["name"];
  nwr["leisure"="fitness_centre"]["name"];
);
out tags center;
"""

# Category names match what the search code filters on
_KINDS = {
    ("amenity", "cafe"): "Coffee shop",
    ("amenity", "restaurant"): "Restaurant",
    ("amenity", "fast_food"): "Restaurant",
    ("amenity", "bar"): "Bar",
    ("amenity", "pub"): "Pub",
    ("tourism", "hotel"): "Hotel",
    ("tourism", "hostel"): "Hostel",
    ("tourism", "guest_house"): "Guest house",
    ("tourism", "attraction"): "Tourist attraction",
    ("tourism", "museum"): "Museum",
    ("tourism", "viewpoint"): "Viewpoint",
    ("natural", "beach"): "Beach",
    ("leisure", "fitness_centre"): "Fitness center",
}

_CUISINES = [
    ({"seafood", "fish"}, "Seafood restaurant"),
    ({"japanese", "sushi", "ramen", "udon"}, "Japanese restaurant"),
    ({"korean", "korean_bbq"}, "Korean restaurant"),
    ({"vietnamese", "pho", "banh_mi", "bun_cha"}, "Vietnamese restaurant"),
]

_ALIASES = {
    "coffee": ["cafe", "café", "coffee", "coffee shop", "cà phê", "ca phe", "quán cà phê"],
    "fitness": ["gym", "fitness", "fitness center", "phòng gym"],
    "hotel": ["hotel", "khách sạn", "khach san"],
    "restaurant": ["restaurant", "nhà hàng", "nha hang", "quán ăn", "quan an"],
    "seafood": ["seafood", "hải sản", "hai san"],
    "beach": ["beach", "bãi biển", "bai bien"],
}
_ALIAS_LOOKUP = {word: target for target, words in _ALIASES.items() for word in words}


def normalize_category(category: str) -> str:
    """Map a word a user or the agent uses to the text stored in places_metadata.category."""
    word = category.strip().lower()
    return _ALIAS_LOOKUP.get(word, word)


def _cuisines(tags: dict) -> list[str]:
    return [c.strip() for c in tags.get("cuisine", "").lower().split(";") if c.strip()]


def to_category(tags: dict) -> str | None:
    """Return the LocalMate category for a set of OSM tags, or None if we do not list it."""
    for key in ("amenity", "tourism", "natural", "leisure"):
        category = _KINDS.get((key, tags.get(key)))
        if category is None:
            continue
        if category == "Restaurant":
            cuisines = set(_cuisines(tags))
            for words, specific in _CUISINES:
                if cuisines & words:
                    return specific
        return category
    return None


def _address(tags: dict) -> str | None:
    if tags.get("addr:full"):
        return tags["addr:full"]
    street = " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")]))
    parts = [street, tags.get("addr:suburb"), tags.get("addr:district"), tags.get("addr:city")]
    return ", ".join(p for p in parts if p) or None


def element_to_place(element: dict) -> dict | None:
    """Convert one Overpass element. Returns None when it cannot be listed."""
    tags = element.get("tags") or {}
    name = tags.get("name") or tags.get("name:vi")
    category = to_category(tags)
    position = element.get("center") or element
    lat, lng = position.get("lat"), position.get("lon")

    if not name or not category or lat is None or lng is None:
        return None

    raw_data = {
        "source": "openstreetmap",
        "opening_hours": tags.get("opening_hours"),
        "phone": tags.get("phone") or tags.get("contact:phone"),
        "website": tags.get("website") or tags.get("contact:website"),
        "cuisine": tags.get("cuisine"),
        "description": tags.get("description:vi") or tags.get("description"),
    }

    return {
        "place_id": f"osm_{element['type']}_{element['id']}",
        "name": name,
        "name_vi": tags.get("name:vi"),
        "category": category,
        "address": _address(tags),
        "lat": lat,
        "lng": lng,
        "tags": _cuisines(tags),
        "raw_data": {k: v for k, v in raw_data.items() if v},
    }


def build_source_text(place: dict) -> str:
    """Text that is embedded for semantic search."""
    raw = place["raw_data"]
    lines = [
        place["category"],
        ", ".join(place["tags"]),
        place["address"],
        raw.get("description"),
        raw.get("opening_hours"),
        "Đà Nẵng",
    ]
    body = "\n".join(line for line in lines if line)
    return f"title: {place['name']} | text: {body}"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def needs_embedding(places: list[dict], existing_hashes: dict[str, str]) -> list[dict]:
    """Places that have no embedding yet, or whose text changed since it was made."""
    return [
        p
        for p in places
        if existing_hashes.get(p["place_id"]) != content_hash(build_source_text(p))
    ]
