"""Graph Tool - PostGIS spatial search with place details and OSM geocoding.

Features:
- Spatial search (find nearby places by coordinates)
- Place details
- Same category places
- OpenStreetMap geocoding fallback
"""

from dataclasses import dataclass, field
from typing import Optional, Any

import httpx
from sqlalchemy import text

from app.places.osm import normalize_category
from app.shared.db.session import async_session_maker


@dataclass
class PlaceResult:
    """Result from nearby places search."""

    place_id: str
    name: str
    category: str
    lat: float
    lng: float
    distance_km: float | None = None
    rating: float | None = None
    description: str | None = None


@dataclass
class NearbyPlace:
    """Nearby place with distance."""

    place_id: str
    name: str
    category: str
    rating: float | None
    distance_km: float


@dataclass
class Review:
    """Place review."""

    text: str
    rating: int
    reviewer: str


@dataclass
class PlaceDetails:
    """Complete place details."""

    place_id: str
    name: str
    category: str
    rating: float | None
    address: str
    phone: str | None = None
    website: str | None = None
    google_maps_url: str | None = None
    description: str | None = None
    specialty: str | None = None
    price_range: str | None = None
    coordinates: dict[str, float] = field(default_factory=dict)
    photos_count: int = 0
    reviews_count: int = 0
    photos: list[str] = field(default_factory=list)
    reviews: list[Review] = field(default_factory=list)
    nearby_places: list[NearbyPlace] = field(default_factory=list)
    same_category: list[dict[str, Any]] = field(default_factory=list)


# Categories the agent may ask for
AVAILABLE_CATEGORIES = [
    "Asian restaurant", "Athletic club", "Badminton court", "Bakery", "Bar",
    "Bistro", "Board game club", "Breakfast restaurant", "Cafe",
    "Cantonese restaurant", "Chicken restaurant", "Chinese restaurant",
    "Cocktail bar", "Coffee shop", "Country food restaurant", "Deli",
    "Dessert shop", "Disco club", "Dumpling restaurant", "Espresso bar",
    "Family restaurant", "Fine dining restaurant", "Fitness center",
    "Food court", "French restaurant", "Game store", "Gym",
    "Hamburger restaurant", "Holiday apartment rental", "Hot pot restaurant",
    "Hotel", "Ice cream shop", "Indian restaurant", "Irish pub",
    "Italian restaurant", "Izakaya restaurant", "Japanese restaurant",
    "Korean barbecue restaurant", "Korean restaurant", "Live music bar",
    "Malaysian restaurant", "Mexican restaurant", "Movie theater",
    "Musical club", "Noodle shop", "Pho restaurant", "Pickleball court",
    "Pizza restaurant", "Ramen restaurant", "Restaurant", "Restaurant or cafe",
    "Rice cake shop", "Sandwich shop", "Seafood restaurant", "Soccer field",
    "Soup shop", "Sports bar", "Sports club", "Sports complex", "Steak house",
    "Sushi restaurant", "Takeout Restaurant", "Tennis court", "Tiffin center",
    "Udon noodle restaurant", "Vegan restaurant", "Vegetarian restaurant",
    "Vietnamese restaurant",
]


# Tool definition for agent
TOOL_DEFINITION = {
    "name": "find_nearby_places",
    "description": """Tìm địa điểm gần một vị trí hoặc lấy chi tiết địa điểm.

Dùng khi:
- Người dùng hỏi về vị trí, khoảng cách, "gần đây", "gần X"
- Cần tìm quán xung quanh một landmark (Cầu Rồng, Mỹ Khê, Bà Nà)
- Lấy chi tiết đầy đủ về một địa điểm cụ thể

Categories: Restaurant, Coffee shop, Cafe, Bar, Hotel, Seafood restaurant, 
Japanese restaurant, Korean restaurant, Gym, Fitness center, v.v.""",
    "parameters": {
        "location": "Tên địa điểm trung tâm (VD: 'Bãi biển Mỹ Khê', 'Cầu Rồng')",
        "category": "Loại địa điểm: restaurant, coffee, hotel, bar, seafood, gym, etc.",
        "max_distance_km": "Khoảng cách tối đa tính theo km (mặc định 5)",
        "limit": "Số kết quả tối đa (mặc định 10)",
    },
}


async def _fetch(sql: str, params: dict) -> list[dict[str, Any]]:
    """Run a read query and return rows as dicts."""
    async with async_session_maker() as session:
        result = await session.execute(text(sql), params)
        return [dict(row) for row in result.mappings()]


def _rating(value: Any) -> float | None:
    """OpenStreetMap places have no rating; keep it empty instead of showing 0 stars."""
    return float(value) if value is not None else None


def _like(value: str) -> str:
    """A LIKE pattern that matches `value` anywhere, with wildcards in it taken literally."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


_POINT = "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography"


async def find_nearby_places(
    lat: float,
    lng: float,
    max_distance_km: float = 5.0,
    category: str | None = None,
    limit: int = 10,
) -> list[PlaceResult]:
    """
    Find nearby places with PostGIS.

    Args:
        lat: Center latitude
        lng: Center longitude
        max_distance_km: Maximum distance in kilometers
        category: Optional category filter
        limit: Maximum results

    Returns:
        List of nearby places ordered by distance
    """
    params: dict[str, Any] = {
        "lat": lat,
        "lng": lng,
        "meters": max_distance_km * 1000,
        "limit": limit,
    }
    category_filter = ""
    if category:
        category_filter = "AND category ILIKE :category"
        params["category"] = _like(normalize_category(category))

    rows = await _fetch(
        f"""
        SELECT place_id, name, category, lat, lng, rating, raw_data,
               ST_Distance(coordinates, {_POINT}) / 1000 AS distance_km
        FROM places_metadata
        WHERE ST_DWithin(coordinates, {_POINT}, :meters) AND is_published {category_filter}
        ORDER BY distance_km
        LIMIT :limit
        """,
        params,
    )

    return [
        PlaceResult(
            place_id=r["place_id"],
            name=r["name"],
            category=r["category"] or "",
            lat=r["lat"],
            lng=r["lng"],
            distance_km=r["distance_km"],
            rating=_rating(r["rating"]),
            description=(r["raw_data"] or {}).get("description"),
        )
        for r in rows
    ]


async def get_place_details(
    place_id: str,
    include_nearby: bool = True,
    include_same_category: bool = True,
    nearby_limit: int = 5,
) -> PlaceDetails | None:
    """
    Get complete place details.

    Photos and reviews are empty: the OpenStreetMap data does not include them.

    Args:
        place_id: The place identifier
        include_nearby: Whether to include nearby places
        include_same_category: Whether to include same category places
        nearby_limit: Limit for nearby/related results

    Returns:
        PlaceDetails or None if not found
    """
    rows = await _fetch(
        """
        SELECT place_id, name, category, address, rating, lat, lng, raw_data
        FROM places_metadata
        WHERE place_id = :place_id
        """,
        {"place_id": place_id},
    )
    if not rows:
        return None

    place = rows[0]
    raw = place["raw_data"] or {}
    details = PlaceDetails(
        place_id=place["place_id"],
        name=place["name"],
        category=place["category"] or "",
        rating=_rating(place["rating"]),
        address=place["address"] or "",
        phone=raw.get("phone"),
        website=raw.get("website"),
        description=raw.get("description"),
        specialty=raw.get("cuisine"),
        coordinates={"lat": place["lat"], "lng": place["lng"]},
    )

    if include_nearby:
        details.nearby_places = await get_nearby_by_relationship(place_id, nearby_limit)

    if include_same_category:
        details.same_category = await get_same_category_places(place_id, nearby_limit)

    return details


async def get_nearby_by_relationship(
    place_id: str,
    limit: int = 5,
    max_distance_km: float = 2.0
) -> list[NearbyPlace]:
    """
    Get places near a given place.

    Args:
        place_id: The source place identifier
        limit: Maximum number of results
        max_distance_km: Maximum distance in km

    Returns:
        List of NearbyPlace objects
    """
    rows = await _fetch(
        """
        SELECT other.place_id, other.name, other.category, other.rating,
               ST_Distance(other.coordinates, here.coordinates) / 1000 AS distance_km
        FROM places_metadata here
        JOIN places_metadata other
          ON other.place_id <> here.place_id
         AND ST_DWithin(other.coordinates, here.coordinates, :meters)
         AND other.is_published
        WHERE here.place_id = :place_id
        ORDER BY distance_km
        LIMIT :limit
        """,
        {"place_id": place_id, "meters": max_distance_km * 1000, "limit": limit},
    )

    return [
        NearbyPlace(
            place_id=r["place_id"],
            name=r["name"],
            category=r["category"] or "",
            rating=_rating(r["rating"]),
            distance_km=round(float(r["distance_km"]), 2),
        )
        for r in rows
    ]


async def get_same_category_places(
    place_id: str,
    limit: int = 5
) -> list[dict[str, Any]]:
    """
    Get other places in the same category, closest first when ratings are equal.

    Args:
        place_id: The source place identifier
        limit: Maximum number of results

    Returns:
        List of places in same category, ordered by rating
    """
    rows = await _fetch(
        """
        SELECT other.place_id, other.name, other.category, other.rating, other.address
        FROM places_metadata here
        JOIN places_metadata other
          ON other.category = here.category AND other.place_id <> here.place_id
         AND other.is_published
        WHERE here.place_id = :place_id
        ORDER BY other.rating DESC NULLS LAST,
                 ST_Distance(other.coordinates, here.coordinates)
        LIMIT :limit
        """,
        {"place_id": place_id, "limit": limit},
    )

    return [
        {
            "place_id": r["place_id"],
            "name": r["name"],
            "category": r["category"] or "",
            "rating": _rating(r["rating"]),
            "address": r["address"] or "",
        }
        for r in rows
    ]


async def geocode_location(location_name: str, country: str = "Vietnam") -> tuple[float, float] | None:
    """
    Geocode a location name using OpenStreetMap Nominatim API.

    Args:
        location_name: Name of the place (e.g., "Cầu Rồng", "Bãi biển Mỹ Khê")
        country: Country to bias search (default: Vietnam)

    Returns:
        (lat, lng) tuple or None if not found
    """
    search_query = f"{location_name}, Da Nang, {country}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": search_query,
                    "format": "json",
                    "limit": 1,
                    "addressdetails": 0,
                },
                headers={
                    "User-Agent": "LocalMate-DaNang/1.0 (travel assistant app)",
                },
            )
            response.raise_for_status()
            data = response.json()

            if data and len(data) > 0:
                lat = float(data[0]["lat"])
                lng = float(data[0]["lon"])
                return (lat, lng)

    except Exception:
        pass

    return None


async def get_location_coordinates(location_name: str) -> tuple[float, float] | None:
    """
    Get coordinates for a location name.

    Order: a sight with exactly this name, then OpenStreetMap Nominatim, then any place
    with this name, then one whose name contains it. Shops and hotels are often named
    after a landmark we do not list ("Bà Nà Hills"), so the map is asked before them.

    Args:
        location_name: Name of the place (e.g., "Khách sạn Rex", "Cầu Rồng")

    Returns:
        (lat, lng) tuple or None if not found
    """
    name = {"name": location_name}
    sight = await _find_by_name(f"lower(name) = lower(:name) AND category IN {_SIGHTS}", name)
    if sight:
        return sight

    osm_result = await geocode_location(location_name)
    if osm_result:
        return osm_result

    return await _find_by_name("lower(name) = lower(:name)", name) or await _find_by_name(
        "name ILIKE :pattern", {"pattern": _like(location_name)}
    )


# A shop is often named after the sight next to it; the sight is what people mean
_SIGHTS = "('Tourist attraction', 'Historic site', 'Beach', 'Museum', 'Viewpoint', 'Market')"


async def _find_by_name(condition: str, params: dict) -> tuple[float, float] | None:
    try:
        rows = await _fetch(
            f"SELECT lat, lng FROM places_metadata WHERE is_published AND {condition} "
            f"ORDER BY category IN {_SIGHTS} DESC NULLS LAST, length(name) LIMIT 1",
            params,
        )
    except Exception:
        return None
    return (rows[0]["lat"], rows[0]["lng"]) if rows else None
