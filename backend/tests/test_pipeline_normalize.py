"""Tests for the places pipeline record, areas and name normalisation."""

import json
import unicodedata

from app.places.pipeline.areas import in_areas
from app.places.pipeline.normalize import normalize_name, normalize_phone
from app.places.pipeline.record import Record


def test_composed_and_decomposed_vietnamese_names_match():
    name = "Quán Bé Ni"
    assert normalize_name(unicodedata.normalize("NFD", name)) == normalize_name(name) == "be ni"


def test_d_with_stroke_and_punctuation():
    assert normalize_name("Đặc Sản Trần - Đà Nẵng") == "dac san tran"


def test_name_made_only_of_generic_words_is_kept():
    assert normalize_name("Cà Phê") == "ca phe"


def test_phone_forms_are_equal():
    assert normalize_phone("0905 123 456") == normalize_phone("+84 905-123-456") == "84905123456"


def test_short_or_empty_phone_is_ignored():
    assert normalize_phone("123") is None


def test_record_survives_a_round_trip():
    record = Record("osm", "node_1", "A", 16.0, 108.2, "ODbL", phones=("84905123456",))
    assert Record.from_dict(json.loads(json.dumps(record.to_dict()))) == record


def test_areas():
    assert in_areas(16.06, 108.22) and in_areas(15.877, 108.33)
    assert not in_areas(15.57, 108.47)
