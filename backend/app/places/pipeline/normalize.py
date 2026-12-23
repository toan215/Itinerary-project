"""Reduce names and phone numbers to a form that can be compared across sources."""

import re
import unicodedata
from functools import lru_cache

# Words that say what kind of place it is or which town it is in, not which place it is
_KINDS = "nha hang|khach san|restaurant|ca phe|coffee|hotel|cafe|quan"
_GENERIC = re.compile(rf"\b(?:{_KINDS}|da nang|danang|hoi an)\b")
_KIND_ONLY = re.compile(rf"\b(?:{_KINDS})\b")


@lru_cache(maxsize=None)
def normalize_name(name: str, keep_towns: bool = False) -> str:
    """Lower case, without accents, punctuation or generic words.

    keep_towns leaves town names in, for when "Chợ Hội An" must not mean any market.
    """
    # NFD splits accents off their letters; "đ" has no such split
    decomposed = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    words = re.sub(r"[\W_]+", " ", unicodedata.normalize("NFC", plain)).split()
    full = " ".join(words)
    if keep_towns:
        full = re.sub(r"\bdanang\b", "da nang", full)
    generic = _KIND_ONLY if keep_towns else _GENERIC
    specific = " ".join(generic.sub(" ", full).split())
    # A name made only of generic words would otherwise become empty
    return specific or full


def normalize_phone(phone: str) -> str | None:
    """Digits with the country code, or None when too short to identify anyone."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 9:
        return None
    return "84" + digits[1:] if digits.startswith("0") else digits
