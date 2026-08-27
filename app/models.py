"""Data models for maps radar."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ALLOWED_STATUS = ("new", "watching", "take", "reject", "done")

STATUS_LABELS = {
    "new": "Новая",
    "watching": "Смотрю",
    "take": "Беру",
    "reject": "Не то",
    "done": "Готово",
}


@dataclass
class FirmCard:
    """A firm found on maps."""

    source: str
    source_id: str
    name: str
    city: str
    query: str
    address: str = ""
    rubric: str = ""
    phone: str = ""
    phones: list[str] = field(default_factory=list)
    website: str = ""
    email: str = ""
    emails: list[str] = field(default_factory=list)
    socials: dict[str, str] = field(default_factory=dict)
    whatsapp: str = ""
    lat: float | None = None
    lon: float | None = None
    rating: float | None = None
    reviews: int | None = None
    hours: str = ""
    maps_url: str = ""

    def to_db_row(self) -> dict[str, Any]:
        import json

        return {
            "source": self.source,
            "source_id": self.source_id,
            "name": self.name,
            "rubric": self.rubric,
            "city": self.city,
            "query": self.query,
            "address": self.address,
            "phone": self.phone,
            "phones_json": json.dumps(self.phones, ensure_ascii=False),
            "website": self.website,
            "email": self.email,
            "emails_json": json.dumps(self.emails, ensure_ascii=False),
            "socials_json": json.dumps(self.socials, ensure_ascii=False),
            "whatsapp": self.whatsapp,
            "lat": self.lat,
            "lon": self.lon,
            "rating": self.rating,
            "reviews": self.reviews,
            "hours": self.hours,
            "maps_url": self.maps_url,
            "has_website": 1 if self.website else 0,
        }


@dataclass
class EnrichResult:
    """Result of website enrichment."""

    firm_id: int
    emails: list[str] = field(default_factory=list)
    socials: dict[str, str] = field(default_factory=dict)
