import pytest

from app.places.pipeline.categories import from_foursquare, from_osm, from_overture, group


def test_osm_keeps_existing_names_and_adds_new_kinds():
    assert from_osm({"amenity": "cafe"}) == "Coffee shop"
    assert from_osm({"amenity": "marketplace"}) == "Market"
    assert from_osm({"historic": "memorial"}) == "Historic site"
    assert from_osm({"shop": "gift"}) == "Souvenir shop"
    assert from_osm({"shop": "car_repair"}) is None


@pytest.mark.parametrize(
    "tags, expected",
    [
        ({"amenity": "restaurant"}, "Restaurant"),
        ({"amenity": "restaurant", "cuisine": "sushi"}, "Japanese restaurant"),
        ({"amenity": "bar"}, "Bar"),
        ({"amenity": "pub"}, "Pub"),
        ({"tourism": "hotel"}, "Hotel"),
        ({"tourism": "hostel"}, "Hostel"),
        ({"tourism": "guest_house"}, "Guest house"),
        ({"tourism": "resort"}, "Hotel"),
        ({"leisure": "resort"}, "Hotel"),
        ({"tourism": "attraction"}, "Tourist attraction"),
        ({"tourism": "museum"}, "Museum"),
        ({"tourism": "viewpoint"}, "Viewpoint"),
        ({"natural": "beach"}, "Beach"),
        ({"historic": "monument"}, "Historic site"),
        ({"shop": "souvenir"}, "Souvenir shop"),
        ({"shop": "mall"}, "Shopping mall"),
        ({"leisure": "spa"}, "Spa"),
        ({"shop": "massage"}, "Spa"),
        ({"tourism": "theme_park"}, "Entertainment"),
        ({"amenity": "cinema"}, "Entertainment"),
        ({"amenity": "bus_station"}, "Transport"),
        ({"aeroway": "aerodrome"}, "Transport"),
        ({"leisure": "fitness_centre"}, "Fitness center"),
        ({"amenity": "bank"}, None),
        ({"historic": "no"}, None),
        ({}, None),
    ],
)
def test_osm_kinds(tags, expected):
    assert from_osm(tags) == expected


def test_osm_historic_does_not_turn_a_business_into_a_sight():
    assert from_osm({"amenity": "bank", "historic": "building"}) is None
    assert from_osm({"amenity": "bank", "historic": "memorial"}) is None


def test_overture_uses_the_most_specific_known_code():
    assert from_overture(["food_and_drink", "restaurant", "seafood_restaurant"], None) == "Seafood restaurant"
    assert from_overture(["food_and_drink", "non_alcoholic_beverage_venue", "coffee_shop"], "coffee_shop") == "Coffee shop"
    assert from_overture(["services_and_business", "home_service", "appliance_repair_service"], "home_service") is None


@pytest.mark.parametrize(
    "code, expected",
    [
        ("restaurant", "Restaurant"),
        ("japanese_restaurant", "Japanese restaurant"),
        ("korean_restaurant", "Korean restaurant"),
        ("vietnamese_restaurant", "Vietnamese restaurant"),
        ("cafe", "Coffee shop"),
        ("bar", "Bar"),
        ("pub", "Pub"),
        ("hotel", "Hotel"),
        ("hostel", "Hostel"),
        ("guest_house", "Guest house"),
        ("resort", "Hotel"),
        ("tourist_attraction", "Tourist attraction"),
        ("museum", "Museum"),
        ("viewpoint", "Viewpoint"),
        ("beach", "Beach"),
        ("market", "Market"),
        ("souvenir_store", "Souvenir shop"),
        ("shopping_mall", "Shopping mall"),
        ("spa", "Spa"),
        ("amusement_park", "Entertainment"),
        ("bus_station", "Transport"),
        ("airport", "Transport"),
        ("gym", "Fitness center"),
    ],
)
def test_overture_codes(code, expected):
    assert from_overture([code], None) == expected


def test_overture_falls_back_to_the_basic_code():
    assert from_overture([], "coffee_shop") == "Coffee shop"
    assert from_overture(["unknown"], None) is None


def test_foursquare_labels():
    assert from_foursquare(["Dining and Drinking > Cafe, Coffee, and Tea House > Coffee Shop"]) == "Coffee shop"


@pytest.mark.parametrize(
    "label, expected",
    [
        ("Dining and Drinking > Restaurant", "Restaurant"),
        ("Dining and Drinking > Restaurant > Seafood Restaurant", "Seafood restaurant"),
        ("Dining and Drinking > Restaurant > Asian Restaurant > Japanese Restaurant > Sushi Restaurant", "Japanese restaurant"),
        ("Dining and Drinking > Restaurant > Asian Restaurant > Korean Restaurant", "Korean restaurant"),
        ("Dining and Drinking > Restaurant > Asian Restaurant > Vietnamese Restaurant", "Vietnamese restaurant"),
        ("Dining and Drinking > Restaurant > Italian Restaurant", "Restaurant"),
        ("Dining and Drinking > Cafe, Coffee, and Tea House", "Coffee shop"),
        ("Dining and Drinking > Bar", "Bar"),
        ("Dining and Drinking > Bar > Cocktail Bar", "Bar"),
        ("Dining and Drinking > Bar > Pub", "Pub"),
        ("Travel and Transportation > Lodging > Hotel", "Hotel"),
        ("Travel and Transportation > Lodging > Hostel", "Hostel"),
        ("Travel and Transportation > Lodging > Bed and Breakfast", "Guest house"),
        ("Travel and Transportation > Lodging > Resort", "Hotel"),
        ("Arts and Entertainment > Museum > History Museum", "Museum"),
        ("Landmarks and Outdoors > Scenic Lookout", "Viewpoint"),
        ("Landmarks and Outdoors > Beach", "Beach"),
        ("Landmarks and Outdoors > Historic and Protected Site", "Historic site"),
        ("Retail > Market > Night Market", "Market"),
        ("Retail > Souvenir Store", "Souvenir shop"),
        ("Retail > Shopping Mall", "Shopping mall"),
        ("Business and Professional Services > Health and Beauty Service > Spa", "Spa"),
        ("Arts and Entertainment > Amusement Park", "Entertainment"),
        ("Travel and Transportation > Transport Hub > Bus Station", "Transport"),
        ("Travel and Transportation > Transport Hub > Airport", "Transport"),
        ("Sports and Recreation > Gym and Studio > Gym", "Fitness center"),
        ("Retail > Automotive Retail", None),
    ],
)
def test_foursquare_kinds(label, expected):
    assert from_foursquare([label]) == expected


def test_foursquare_skips_unknown_labels():
    assert from_foursquare(["Retail > Automotive Retail", "Retail > Shopping Mall"]) == "Shopping mall"
    assert from_foursquare([]) is None


def test_groups():
    assert group("Coffee shop") == "food" and group("Hotel") == "lodging" and group(None) is None


def test_every_mapped_category_has_a_group():
    from app.places.pipeline import categories as c

    mapped = set(c._OSM.values()) | set(c._OVERTURE.values()) | set(c._FOURSQUARE.values())
    assert {name for name in mapped if group(name) is None} == set()
    assert group("Seafood restaurant") == "food"
    assert group("Historic site") == "sight"
    assert group("Shopping mall") == "shopping"
    assert group("Spa") == "service"
    assert group("Transport") == "transport"


def test_osm_historic_place_of_worship_is_a_sight():
    assert from_osm({"amenity": "place_of_worship", "historic": "monument"}) == "Historic site"


def test_osm_historic_school_is_not_a_sight():
    assert from_osm({"amenity": "school", "historic": "monument"}) is None


@pytest.mark.parametrize(
    "name",
    ["Di Tích Lịch Sử Thành Cổ Điện Hải", "Chùa Linh Ứng", "Quan Kong Temple", "Nhà cổ Tấn Ký"],
)
def test_overture_historic_site_with_a_heritage_name(name):
    hierarchy = ["cultural_and_historic", "historic_site"]
    assert from_overture(hierarchy, "historic_site", name) == "Historic site"


@pytest.mark.parametrize(
    "name", ["Căn hộ Đà Nẵng Plaza", "Sochu Milk Tea", "SAM Towers", "Đỉnh Tower Apartment", "Apartments Lê Đình Diên", "Đá Mỹ Nghệ Trần Đình Lực"]
)
def test_overture_historic_site_without_a_heritage_name_is_dropped(name):
    hierarchy = ["cultural_and_historic", "historic_site"]
    assert from_overture(hierarchy, "historic_site", name) is None


@pytest.mark.parametrize(
    ("code", "category"),
    [
        ("diner", "Restaurant"),
        ("bubble_tea_shop", "Coffee shop"),
        ("tea_room", "Coffee shop"),
        ("ice_cream_shop", "Coffee shop"),
        ("dessert_shop", "Coffee shop"),
        ("holiday_rental_home", "Guest house"),
        ("service_apartment", "Guest house"),
        ("lodge", "Guest house"),
    ],
)
def test_overture_food_and_lodging_codes(code, category):
    assert from_overture([code], code, "x") == category


@pytest.mark.parametrize(
    "name",
    ["Gia đình Bắp", "Quán Ăn Gia Đình", "Nhà hàng Lăng Cô", "Cafe Phố Cổ", "Old House Coffee",
     "Temple Bar", "Bánh Mì Đình"],
)
def test_business_names_with_heritage_words_are_not_sights(name):
    assert from_overture(["historic_site"], "historic_site", name) is None


@pytest.mark.parametrize(
    "name", ["Hội Quán Phúc Kiến", "Di Tich Lich Su Toc Ho Pham", "Nha Tho Toc Nguyen"]
)
def test_heritage_names_still_count(name):
    assert from_overture(["historic_site"], "historic_site", name) == "Historic site"


@pytest.mark.parametrize(
    "name", ["Chùa Quán Thế Âm", "Miếu Bà Quán Khái", "Nhà thờ Lăng Cô", "Đình làng Bàu Cạn"]
)
def test_a_leading_temple_word_outweighs_a_business_word(name):
    assert from_overture(["historic_site"], "historic_site", name) == "Historic site"
