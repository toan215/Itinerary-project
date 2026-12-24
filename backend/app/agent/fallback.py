"""The answer when the places were found but no model could write about them."""

from app.shared.ai_quota import MESSAGE, AIQuotaExhausted

MAX_LISTED = 5


def places_answer(items: list, error: Exception | None = None) -> tuple[str, list[str]] | None:
    """A plain list built from tool results.

    With no place to name: None, so the outage is reported, unless the daily quota is
    the reason, which the user is told.
    """
    out_of_quota = isinstance(error, AIQuotaExhausted)
    places = {}
    for item in items:
        if isinstance(item, dict) and item.get("place_id") and item.get("name"):
            places.setdefault(item["place_id"], item)
    if not places:
        return (MESSAGE, []) if out_of_quota else None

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

    reason = MESSAGE if out_of_quota else "Trợ lý AI đang quá tải nên chưa viết được câu trả lời."
    return f"{reason} Đây là các địa điểm tìm được:\n\n" + "\n".join(lines), list(places)[:MAX_LISTED]
