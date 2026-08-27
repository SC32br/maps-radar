"""Base collector protocol."""

from __future__ import annotations

from typing import Protocol

from app.models import FirmCard


class Collector(Protocol):
    """Interface for map data collectors."""

    name: str

    def collect(
        self, city: str, query: str, max_pages: int = 5, max_cards: int = 100
    ) -> list[FirmCard]:
        """Collect firms for a city and query."""
        ...
