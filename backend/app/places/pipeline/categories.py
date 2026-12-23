"""Map each source's own categories to LocalMate categories. Anything not listed is None."""

import re
import unicodedata

from app.places.osm import to_category

# OSM kinds that app.places.osm does not list
_OSM = {
    ("amenity", "marketplace"): "Market",
    ("amenity", "cinema"): "Entertainment",
    ("amenity", "theatre"): "Entertainment",
    ("amenity", "nightclub"): "Entertainment",
    ("amenity", "karaoke_box"): "Entertainment",
    ("amenity", "spa"): "Spa",
    ("amenity", "bus_station"): "Transport",
    ("aeroway", "aerodrome"): "Transport",
    ("tourism", "resort"): "Hotel",
    ("tourism", "theme_park"): "Entertainment",
    ("tourism", "zoo"): "Entertainment",
    ("tourism", "aquarium"): "Entertainment",
    ("leisure", "resort"): "Hotel",
    ("leisure", "spa"): "Spa",
    ("leisure", "water_park"): "Entertainment",
    ("leisure", "amusement_arcade"): "Entertainment",
    ("leisure", "bowling_alley"): "Entertainment",
    ("shop", "gift"): "Souvenir shop",
    ("shop", "souvenir"): "Souvenir shop",
    ("shop", "mall"): "Shopping mall",
    ("shop", "massage"): "Spa",
    ("historic", "archaeological_site"): "Historic site",
    ("historic", "castle"): "Historic site",
    ("historic", "citywalls"): "Historic site",
    ("historic", "fort"): "Historic site",
    ("historic", "memorial"): "Historic site",
    ("historic", "monument"): "Historic site",
    ("historic", "ruins"): "Historic site",
    ("historic", "tomb"): "Historic site",
}

_OVERTURE = {
    "restaurant": "Restaurant",
    "fast_food_restaurant": "Restaurant",
    "seafood_restaurant": "Seafood restaurant",
    "japanese_restaurant": "Japanese restaurant",
    "sushi_restaurant": "Japanese restaurant",
    "korean_restaurant": "Korean restaurant",
    "vietnamese_restaurant": "Vietnamese restaurant",
    "cafe": "Coffee shop",
    "coffee_shop": "Coffee shop",
    "bar": "Bar",
    "pub": "Pub",
    "hotel": "Hotel",
    "resort": "Hotel",
    "beach_resort": "Hotel",
    "diner": "Restaurant",
    "bubble_tea_shop": "Coffee shop",
    "tea_room": "Coffee shop",
    "dessert_shop": "Coffee shop",
    "ice_cream_shop": "Coffee shop",
    "holiday_rental_home": "Guest house",
    "service_apartment": "Guest house",
    "lodge": "Guest house",
    "cottage": "Guest house",
    "cabin": "Guest house",
    "hostel": "Hostel",
    "guest_house": "Guest house",
    "bed_and_breakfast": "Guest house",
    "tourist_attraction": "Tourist attraction",
    "museum": "Museum",
    "art_museum": "Museum",
    "history_museum": "Museum",
    "viewpoint": "Viewpoint",
    "scenic_lookout": "Viewpoint",
    "beach": "Beach",
    "historic_site": "Historic site",
    "monument": "Historic site",
    "market": "Market",
    "night_market": "Market",
    "farmers_market": "Market",
    "public_market": "Market",
    "souvenir_store": "Souvenir shop",
    "souvenir_shop": "Souvenir shop",
    "gift_shop": "Souvenir shop",
    "shopping_mall": "Shopping mall",
    "shopping_center": "Shopping mall",
    "spa": "Spa",
    "day_spa": "Spa",
    "massage": "Spa",
    "amusement_park": "Entertainment",
    "water_park": "Entertainment",
    "movie_theater": "Entertainment",
    "cinema": "Entertainment",
    "night_club": "Entertainment",
    "karaoke": "Entertainment",
    "bowling_alley": "Entertainment",
    "zoo": "Entertainment",
    "aquarium": "Entertainment",
    "bus_station": "Transport",
    "airport": "Transport",
    "gym": "Fitness center",
    "fitness_center": "Fitness center",
}

# Keys are lower-cased Foursquare category names
_FOURSQUARE = {
    "restaurant": "Restaurant",
    "fast food restaurant": "Restaurant",
    "seafood restaurant": "Seafood restaurant",
    "japanese restaurant": "Japanese restaurant",
    "sushi restaurant": "Japanese restaurant",
    "korean restaurant": "Korean restaurant",
    "vietnamese restaurant": "Vietnamese restaurant",
    "cafe, coffee, and tea house": "Coffee shop",
    "café": "Coffee shop",
    "coffee shop": "Coffee shop",
    "bar": "Bar",
    "pub": "Pub",
    "hotel": "Hotel",
    "resort": "Hotel",
    "hostel": "Hostel",
    "bed and breakfast": "Guest house",
    "guest house": "Guest house",
    "tourist attraction": "Tourist attraction",
    "museum": "Museum",
    "scenic lookout": "Viewpoint",
    "beach": "Beach",
    "historic and protected site": "Historic site",
    "monument": "Historic site",
    "market": "Market",
    "night market": "Market",
    "farmers market": "Market",
    "souvenir store": "Souvenir shop",
    "gift store": "Souvenir shop",
    "shopping mall": "Shopping mall",
    "spa": "Spa",
    "massage clinic": "Spa",
    "amusement park": "Entertainment",
    "water park": "Entertainment",
    "movie theater": "Entertainment",
    "night club": "Entertainment",
    "karaoke bar": "Entertainment",
    "bowling alley": "Entertainment",
    "zoo": "Entertainment",
    "aquarium": "Entertainment",
    "bus station": "Transport",
    "airport": "Transport",
    "gym and studio": "Fitness center",
    "gym": "Fitness center",
}

_GROUPS = {
    "food": [
        "Restaurant",
        "Seafood restaurant",
        "Japanese restaurant",
        "Korean restaurant",
        "Vietnamese restaurant",
        "Coffee shop",
        "Bar",
        "Pub",
    ],
    "lodging": ["Hotel", "Hostel", "Guest house"],
    "sight": ["Tourist attraction", "Museum", "Viewpoint", "Beach", "Historic site"],
    "shopping": ["Market", "Souvenir shop", "Shopping mall"],
    "service": ["Spa", "Entertainment", "Fitness center"],
    "transport": ["Transport"],
}
_GROUP_LOOKUP = {category: name for name, categories in _GROUPS.items() for category in categories}


def from_osm(tags: dict) -> str | None:
    """Category for a set of OSM tags. The names app.places.osm already uses win."""
    category = to_category(tags)
    if category:
        return category
    # A bank, shop or office in an old building is not a sight, but an old temple is
    amenity = tags.get("amenity") not in (None, "place_of_worship")
    in_use = amenity or "shop" in tags or "office" in tags
    items = (item for item in tags.items() if not (in_use and item[0] == "historic"))
    return next((_OSM[item] for item in items if item in _OSM), None)


# Overture puts apartments, tour desks and tea shops under historic_site, so the name
# has to say it is a heritage place. Matched with accents: "Đỉnh" is not "Đình"
_HERITAGE = re.compile(
    r"\b(?:di tích|chùa|(?<!gia )đình|đền|miếu|lăng|nhà thờ|nhà cổ|hội quán|thành cổ|phố cổ|tháp chăm|"
    r"tượng đài|đài tưởng niệm|nghĩa trang|temple|pagoda|church|cathedral|assembly hall|"
    r"communal house|ancient house|old house|citadel|memorial|monument|relic|sanctuary|"
    r"di tich|nha tho)\b"
)

# "Đình" is also a middle name, so a business word outweighs a heritage word
_NOT_HERITAGE = re.compile(r"\b(?:apartments?|căn hộ|hotel|homestay|villa|điêu khắc|mỹ nghệ|"
    r"(?<!hội )quán|nhà hàng|cafe|cà phê|coffee|restaurant|bar|tạp hóa|tạp hoá|bánh mì|lăng cô)\b")

# A name that opens with one of these is that place, whatever follows ("Chùa Quán Thế Âm")
_TEMPLE_FIRST = re.compile(r"^(?:chùa|miếu|đền|nhà thờ|đình làng)\b")


def from_overture(hierarchy: list[str], basic: str | None, name: str = "") -> str | None:
    """Category for an Overture place, from the most specific code we know."""
    for code in [*reversed(hierarchy), basic]:
        if code == "historic_site":
            text = unicodedata.normalize("NFC", name.casefold())
            heritage = _TEMPLE_FIRST.search(text) or (
                _HERITAGE.search(text) and not _NOT_HERITAGE.search(text)
            )
            return "Historic site" if heritage else None
        if code in _OVERTURE:
            return _OVERTURE[code]
    return None


def from_foursquare(labels: list[str]) -> str | None:
    """Category for a Foursquare place. The first label we know decides."""
    for label in labels:
        for part in reversed(label.split(" > ")):
            category = _FOURSQUARE.get(part.strip().lower())
            if category:
                return category
    return None


def group(category: str | None) -> str | None:
    """Broad group of a LocalMate category."""
    return _GROUP_LOOKUP.get(category)
