"""The shape every source adapter turns its raw data into."""

from dataclasses import asdict, dataclass

_TUPLE_FIELDS = ("phones", "websites", "socials")


@dataclass(frozen=True)
class Record:
    source: str  # "osm" | "overture" | "foursquare"
    source_id: str
    name: str
    lat: float
    lng: float
    license: str
    raw_category: str = ""
    category: str | None = None
    name_vi: str | None = None
    address: str | None = None
    phones: tuple[str, ...] = ()
    websites: tuple[str, ...] = ()
    socials: tuple[str, ...] = ()
    opening_hours: str | None = None
    description: str | None = None
    confidence: float | None = None
    closed: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Record":
        # JSON has no tuples, so turn the lists back into them
        return cls(**{k: tuple(v) if k in _TUPLE_FIELDS else v for k, v in d.items()})
