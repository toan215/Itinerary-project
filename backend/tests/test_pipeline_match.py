import pytest

from app.places.pipeline.match import cluster, distance_m, same_place
from app.places.pipeline.merge import merge
from app.places.pipeline.record import Record


def rec(name, lat=16.0600, source="osm", sid="1", category="Restaurant", phones=(), lng=108.22):
    return Record(source, sid, name, lat, lng, "x", category=category, phones=phones)


def ids(groups):
    return [[r.source_id for r in g] for g in groups]


def test_distance_is_in_metres():
    assert 110 < distance_m(rec("A"), rec("A", lat=16.0610)) < 112


def test_same_name_nearby_matches():
    assert same_place(rec("Quán Bé Ni"), rec("Bé Ni", lat=16.0605, source="overture"))


def test_close_spelling_matches_only_very_near():
    assert same_place(rec("Madame Lan"), rec("Madam Lan", lat=16.0603))
    assert not same_place(rec("Madame Lan"), rec("Madam Lan", lat=16.0606))


def test_chain_branches_stay_apart():
    assert not same_place(rec("Highlands Coffee"), rec("Highlands Coffee", lat=16.0627))


def test_numbered_name_is_another_place():
    assert not same_place(rec("Bé Ni"), rec("Bé Ni 2", lat=16.0601))


def test_numbered_name_is_another_place_even_with_one_phone():
    phone = ("84905123456",)
    assert not same_place(rec("Bé Ni", phones=phone), rec("Bé Ni 2", lat=16.0601, phones=phone))


def test_empty_normalised_names_do_not_match():
    assert not same_place(rec("!!!"), rec("???", source="overture"))


def test_empty_normalised_names_still_match_by_phone():
    phone = ("84905123456",)
    assert same_place(rec("!!!", phones=phone), rec("???", phones=phone))


def test_cafe_and_hotel_with_one_name_stay_apart():
    assert not same_place(rec("An", category="Coffee shop"), rec("An", category="Hotel"))


def test_unknown_category_does_not_block_a_match():
    assert same_place(rec("An", category=None), rec("An", category="Hotel"))


def test_shared_phone_matches_different_spelling():
    phone = ("84905123456",)
    assert same_place(
        rec("Ni Seafood", phones=phone), rec("Hải sản Bé Ni", lat=16.0610, phones=phone)
    )


def test_clusters_do_not_chain_and_ignore_input_order():
    a, b, c = rec("A", sid="1"), rec("A", lat=16.0608, sid="2"), rec("A", lat=16.0616, sid="3")
    assert ids(cluster([c, b, a])) == [["1", "2"], ["3"]]


def test_cluster_orders_by_source_rank():
    records = [rec("A", source=s, sid=s) for s in ("foursquare", "overture", "osm")]
    assert ids(cluster(records)) == [["osm", "overture", "foursquare"]]


def test_phone_match_is_found_across_grid_cells():
    # ~199 m apart, at many offsets from the cell borders, along both axes
    phone = ("84905123456",)
    for step in range(30):
        shift = step * 0.0001
        for dlat, dlng in ((0.00179, 0), (0, 0.00186), (-0.00179, 0), (0, -0.00186)):
            a = rec("Sea Star", lat=16.06 + shift, lng=108.22 + shift, sid="1", phones=phone)
            b = rec("Sea Star Lounge", lat=a.lat + dlat, lng=a.lng + dlng, sid="2", phones=phone)
            assert 190 < distance_m(a, b) <= 200
            assert ids(cluster([a, b])) == [["1", "2"]]


def test_first_cluster_wins_when_two_match():
    # 3 is 78 m from both; the cell of 2 is visited before the cell of 1
    records = [
        rec("A", lat=16.0595, sid="1"),
        rec("A", lat=16.0581, sid="2"),
        rec("A", lat=16.0588, sid="3"),
    ]
    assert ids(cluster(records)) == [["1", "3"], ["2"]]


def test_uncategorised_record_never_leads_or_joins_two_kinds():
    phone = ("84905123456",)
    records = [
        rec(name, lat=lat, source="overture", sid=sid, category=category, phones=phone)
        for sid, name, category, lat in (
            ("1", "Công ty ABC", None, 16.0600),
            ("2", "Biển Xanh Hotel", "Hotel", 16.0605),
            ("3", "Nhà hàng Sóng", "Restaurant", 16.0610),
        )
    ]
    places = [merge(g) for g in cluster(records)]
    # the company shares the number but not a word of either name
    assert [[sid for _, sid in p["sources"]] for p in places] == [["2"], ["3"], ["1"]]
    assert "Công ty ABC" not in [p["name"] for p in places if p["is_published"]]


def test_shared_phone_does_not_match_across_category_groups():
    phone = ("84905123456",)
    assert not same_place(
        rec("An", category="Hotel", phones=phone), rec("An", category="Restaurant", phones=phone)
    )


def _place(name, category="Restaurant", lat=16.06, source="overture", source_id=None, phones=()):
    return Record(
        source=source,
        source_id=source_id or name,
        name=name,
        lat=lat,
        lng=108.22,
        license="x",
        category=category,
        phones=phones,
    )


# 0.0001 degrees of latitude is about 11 m
@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Cà phê Tiệm nhà Vui", "Giặt sấy a béo"),
        ("Dong Nguyen Homestay Riverside", "Hoi An Vespa Discovery"),
        ("Đá Ngũ Hành Sơn", "Chùa Non Nước"),
        ("HoBong Cafe", "Saranai Beach House"),
    ],
)
def test_a_shared_phone_alone_does_not_join_unrelated_names(first, second):
    a = _place(first, phones=("84905000111",))
    b = _place(second, category=None, phones=("84905000111",))
    assert not same_place(a, b)


@pytest.mark.parametrize(
    ("first", "second"),
    [("LaMer Premium Spa", "La Mer Spa and Beauty Center"), ("Duyên", "Oc Duyên")],
)
def test_a_shared_phone_joins_related_names(first, second):
    a = _place(first, phones=("84905000111",))
    b = _place(second, lat=16.0611, phones=("84905000111",))
    assert same_place(a, b)


@pytest.mark.parametrize(
    ("first", "second", "category"),
    [
        ("Euro Star", "Euro Star Riverside Hotel", "Hotel"),
        ("Heineken Bar & Kitchen", "Heineken Bar", "Bar"),
        ("Anywhere", "Anywhere Coffee & Workstation", "Coffee shop"),
        ("Dolphin Bar & Kitchen", "Dolphin Kitchen and Bar", "Restaurant"),
        ("Cộng Cà Phê", "Cong Caphe", "Coffee shop"),
        ("Phuc An", "Phúc An Homestay", "Hotel"),
    ],
)
def test_type_words_do_not_split_one_place(first, second, category):
    assert same_place(_place(first, category), _place(second, category, lat=16.0601))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Blooming Tower A", "Blooming Tower B"),
        ("Le Nuoi Villa", "Le Dust Villa"),
        ("Vivian Villa & Apartment", "Lahome Villa Apartment"),
        ("Coffee Shop", "The Coffee"),
    ],
)
def test_different_places_stay_apart(first, second):
    assert not same_place(_place(first, "Hotel"), _place(second, "Hotel", lat=16.0601))


def test_shared_core_name_needs_to_be_close_and_categorised():
    a = _place("Monaco", "Hotel")
    # one word is too little to reach past 50 m
    assert not same_place(a, _place("Monaco Resort Hoi An Beach", "Hotel", lat=16.0607))
    assert not same_place(a, _place("Euro Star Travel", None, lat=16.0601))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Cơm Gà", "Cơm Gà A Hải"),
        ("Nhà hàng Hải Sản", "Hải Sản Bé Nụ"),
        ("Mì Quảng", "Mì Quảng Bà Mua"),
        ("Hotel Danang Beach", "Hoi An Beach Resort"),
    ],
)
def test_a_dish_name_is_not_every_shop_that_sells_it(first, second):
    assert not same_place(_place(first), _place(second, lat=16.0601))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Máy Hút Ẩm", "Máy Lọc Nước"),
        ("Tham Yoga tại Đà Nẵng", "Kính bơi Speedo tại Đà Nẵng"),
        ("Đại lý lốp xe Dunlop", "Độ Xe Sh Việt Nam"),
        ("Seafood Hoa Sen Garden", "Tiệm Hoa Ngọc Lan"),
    ],
)
def test_a_common_word_does_not_relate_two_names(first, second):
    phones = ("84905000111",)
    assert not same_place(_place(first, phones=phones), _place(second, phones=phones))


def test_identical_names_with_a_shared_phone_match_at_150_m():
    phones = ("84905000111",)
    a = _place("The Coffee", phones=phones)
    assert same_place(a, _place("The Coffee", lat=16.06135, phones=phones))


@pytest.mark.parametrize(
    ("first", "second", "category"),
    [
        ("Dhaba", "Dhaba 28", "Restaurant"),
        ("Green Coffee", "Green Coffee 165", "Coffee shop"),
        ("Dalky", "Dalky Kafe", "Coffee shop"),
        ("Orange House Apartment", "OYO 475 Orange House", "Guest house"),
        ("Cơm gà Trần Tống", "Cơm Gà Trần Tống - 107 Phạm Văn Nghị", "Restaurant"),
        ("Seavitel", "Seavitel Beach Hotel - DaNang", "Hotel"),
        ("Victoria Hoi An Beach Resort and Spa", "Khách Sạn Victoria, Hội An", "Hotel"),
    ],
)
def test_extra_wording_does_not_split_one_place(first, second, category):
    assert same_place(_place(first, category), _place(second, category, lat=16.0601))


def test_two_distinctive_words_match_at_80_m():
    a = _place("Lemon Tree Boutique Hotel", "Hotel")
    assert same_place(a, _place("Lemon Tree Hotel Resort", "Hotel", lat=16.0607))


@pytest.mark.parametrize(
    ("first", "second", "category", "lat"),
    [
        ("Bé Ni", "Bé Ni 2", "Restaurant", 16.0601),
        ("Dhaba", "Dhaba 28", "Restaurant", 16.0604),
        ("Bún chả cá Hờn", "Bún chả cá 109", "Restaurant", 16.0601),
        ("Hoa Binh Hotel", "Hoa Binh Hostel", "Hotel", 16.0607),
        ("Bún Chả Cá Bà Lữ", "Bún Chả Cá Bà Ân", "Restaurant", 16.0601),
        ("An Bang Beach Hideaway", "An Bang Beach Holidays", "Hotel", 16.0601),
        ("My Khe Beach", "My Khe", "Beach", 16.0607),
    ],
)
def test_extra_wording_rules_keep_neighbours_apart(first, second, category, lat):
    assert not same_place(_place(first, category), _place(second, category, lat=lat))


@pytest.mark.parametrize(
    ("first", "second", "category"),
    [
        ("hoamy II Hotel", "Hoa My II", "Hotel"),
        ("ANs - Vegeterian Cuisine", "AN's Vegetarian Cuisine", "Restaurant"),
        ("Coica Be Van", "Gỏi Cá Bé Vân", "Restaurant"),
    ],
)
def test_spelling_variants_are_one_place(first, second, category):
    assert same_place(_place(first, category), _place(second, category, lat=16.0601))


def test_a_beer_stall_is_not_every_beer_stall():
    a = _place("Bia Tô", "Bar")
    assert not same_place(a, _place("Bia Tô Lão Đại", "Bar", lat=16.0601))


@pytest.mark.parametrize(
    ("first", "second", "category", "lat"),
    [
        ("Cơm Tấm - 3 Chị Em", "Cơm Tấm - 3 Cô Gái", "Restaurant", 16.0607),
        ("Bánh Mì - 2 Cô Tiên", "Bánh Mì", "Restaurant", 16.0607),
        ("Coffee - 1 Thoáng Hội An", "Coffee - 7 Kỳ Quan", "Coffee shop", 16.0607),
        ("Mì Quảng - 45 Trần Phú", "Mì Quảng - 90 Lê Lợi", "Restaurant", 16.0604),
        ("My Khe Beach Hotel", "My Khe Hostel", "Hotel", 16.0607),
        ("Son Tra Hotel", "Son Tra Beach Resort", "Hotel", 16.0608),
        ("Cam Thanh Homestay", "Cam Thanh Villa", "Guest house", 16.0608),
        ("Tạp Hóa", "Tạp Hóa 37", None, 16.0601),
        ("Nhà Nghỉ", "Nhà Nghỉ 24", "Guest house", 16.0601),
        ("Cơm Tấm", "Cơm Tấm 68", "Restaurant", 16.0601),
    ],
)
def test_generic_and_area_names_do_not_identify_a_place(first, second, category, lat):
    assert not same_place(_place(first, category), _place(second, category, lat=lat))
