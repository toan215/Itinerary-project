"""The areas the pipeline collects places for."""

# (south, west, north, east)
AREAS: dict[str, tuple[float, float, float, float]] = {
    "da_nang": (15.92, 107.95, 16.20, 108.35),
    "hoi_an": (15.84, 108.27, 15.93, 108.42),
}


def in_areas(lat: float, lng: float) -> bool:
    return any(
        south <= lat <= north and west <= lng <= east
        for south, west, north, east in AREAS.values()
    )
