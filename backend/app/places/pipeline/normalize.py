"""Reduce names and phone numbers to a form that can be compared across sources."""

import re
import unicodedata

# Words that say what kind of place it is or which town it is in, not which place it is
_GENERIC = re.compile(
    r"\b(?:nha hang|khach san|restaurant|da nang|ca phe|coffee|danang|hoi an|hotel|cafe|quan)\b"
)


def normalize_name(name: str) -> str:
    """Lower case, without accents, punctuation or generic words."""
    # NFD splits accents off their letters; "đ" has no such split
    decomposed = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    words = re.sub(r"[\W_]+", " ", unicodedata.normalize("NFC", plain)).split()
    full = " ".join(words)
    specific = " ".join(_GENERIC.sub(" ", full).split())
    # A name made only of generic words would otherwise become empty
    return specific or full


def normalize_phone(phone: str) -> str | None:
    """Digits with the country code, or None when too short to identify anyone."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 9:
        return None
    return "84" + digits[1:] if digits.startswith("0") else digits
