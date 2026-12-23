"""The answer when the places were found but no model could write about them."""

MAX_LISTED = 5


def places_answer(items: list) -> tuple[str, list[str]] | None:
    """A plain list built from tool results, or None when they name no place."""
    places = {}
    for item in items:
        if isinstance(item, dict) and item.get("place_id") and item.get("name"):
            places.setdefault(item["place_id"], item)
    if not places:
        return None

    lines = []
    for number, place in enumerate(list(places.values())[:MAX_LISTED], 1):
        line = f"{number}. **{place['name']}**"
        if place.get("category"):
            line += f" ({place['category']})"
        distance = place.get("distance_km")
        if distance is not None:
            # round(x, -1) keeps metres readable: 156 -> 160
            line += f", cách {round(distance * 1000, -1):.0f} m" if distance < 1 else f", cách {distance:.1f} km"
        lines.append(line)

    text = "Trợ lý AI đang quá tải nên chưa viết được câu trả lời. Đây là các địa điểm tìm được:\n\n"
    return text + "\n".join(lines), list(places)[:MAX_LISTED]
