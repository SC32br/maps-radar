"""Yandex Maps HTTP collector.

No API key. Two parsing strategies:
1. Embedded JSON after "requestQuery" (~25 items per page)
2. Org page state-view JSON for full card data

Uses ll={lon},{lat}&z={zoom} for center point.
Note: Yandex coordinates in items are [lon, lat], not [lat, lon].
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from typing import Any

import httpx

from app.models import FirmCard

logger = logging.getLogger(__name__)

SEARCH_URL = "https://yandex.ru/maps/"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

ITEMS_PER_PAGE = 25

STATE_VIEW_PATTERN = re.compile(
    r'<script type="application/json" class="state-view">([^<]*)</script>'
)


class YandexMapsCollector:
    """Collector for Yandex Maps via HTTP.

    No API key required. Parses embedded JSON from search HTML.
    """

    name = "yandex"

    def __init__(self) -> None:
        self.client = httpx.Client(
            timeout=30.0,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )

    def _sleep(self) -> None:
        time.sleep(random.uniform(0.5, 1.0))

    def _extract_items_json(self, html: str) -> list[dict[str, Any]]:
        """Extract items array from embedded JSON in HTML.

        Looks for "requestQuery" then finds the first "items":[ array.
        Uses bracket matching to extract the full array.
        """
        anchor = '"requestQuery"'
        pos = html.find(anchor)
        if pos == -1:
            logger.warning("Yandex: anchor 'requestQuery' not found")
            return []

        items_match = re.search(r'"items"\s*:\s*\[', html[pos:])
        if not items_match:
            logger.warning("Yandex: 'items' array not found after anchor")
            return []

        start_idx = pos + items_match.end() - 1
        return self._extract_json_array(html, start_idx)

    def _extract_json_array(self, text: str, start: int) -> list[dict[str, Any]]:
        """Extract JSON array using bracket matching, skipping strings."""
        if start >= len(text) or text[start] != "[":
            return []

        depth = 0
        in_string = False
        escape_next = False
        end = start

        for i in range(start, len(text)):
            ch = text[i]

            if escape_next:
                escape_next = False
                continue

            if ch == "\\":
                escape_next = True
                continue

            if ch == '"' and not escape_next:
                in_string = not in_string
                continue

            if in_string:
                continue

            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break

        if depth != 0:
            logger.warning("Yandex: bracket mismatch in items array")
            return []

        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError as e:
            logger.warning("Yandex: JSON decode error: %s", e)
            return []

    def _fetch_org_page(self, url: str) -> dict[str, Any] | None:
        """Fetch org page and parse state-view JSON."""
        try:
            resp = self.client.get(url)
            if resp.status_code != 200:
                return None

            html = resp.text
            match = STATE_VIEW_PATTERN.search(html)
            if not match:
                return None

            content = match.group(1)
            data = json.loads(content)

            stack = data.get("stack", [])
            if not stack:
                return None

            results = stack[0].get("results", {})
            items = results.get("items", [])
            if not items:
                return None

            return items[0]
        except Exception as e:
            logger.debug("Yandex: failed to fetch org page %s: %s", url, e)
            return None

    def _item_to_card(
        self, item: dict[str, Any], city: str, query: str
    ) -> FirmCard | None:
        """Convert Yandex item to FirmCard."""
        source_id = item.get("id") or item.get("seoname")
        title = item.get("title") or item.get("name")

        if not source_id or not title:
            return None

        address_data = item.get("address", {})
        address = address_data.get("fullAddress", "") or address_data.get("text", "")

        coords = item.get("coordinates")
        lat, lon = None, None
        if coords and len(coords) >= 2:
            lon, lat = coords[0], coords[1]

        phones_data = item.get("phones", [])
        phones = []
        for p in phones_data:
            if isinstance(p, dict):
                formatted = p.get("formatted") or p.get("value")
                if formatted:
                    phones.append(formatted)
            elif isinstance(p, str):
                phones.append(p)
        phone = phones[0] if phones else ""

        urls = item.get("urls", [])
        website = ""
        for u in urls:
            if isinstance(u, dict):
                href = u.get("href", "")
            else:
                href = str(u)
            if href and "yandex" not in href.lower():
                website = href
                break

        categories = item.get("categories", [])
        rubric = ""
        if categories:
            if isinstance(categories[0], dict):
                rubric = categories[0].get("name", "")
            else:
                rubric = str(categories[0])

        rating_data = item.get("ratingData", {})
        rating = rating_data.get("ratingValue") or rating_data.get("rating")
        reviews = rating_data.get("ratingCount") or rating_data.get("ratingsCount")

        hours = item.get("workingTimeText", "") or item.get("workingTime", "")
        if isinstance(hours, dict):
            hours = hours.get("text", "")
        if isinstance(hours, str):
            hours = hours.replace(";", ",")

        socials = {}
        social_links = item.get("socialLinks", [])
        for link in social_links:
            if isinstance(link, dict):
                href = link.get("href", "")
                stype = link.get("type", "")
                if not stype and href:
                    if "vk.com" in href:
                        stype = "vk"
                    elif "t.me" in href or "telegram" in href:
                        stype = "telegram"
                    elif "instagram" in href:
                        stype = "instagram"
                if stype and href:
                    socials[stype] = href

        seoname = item.get("seoname", "")
        maps_url = (
            f"https://yandex.ru/maps/org/{seoname}/{source_id}/" if seoname else ""
        )

        return FirmCard(
            source="yandex",
            source_id=str(source_id),
            name=title,
            city=city,
            query=query,
            address=address,
            rubric=rubric,
            phone=phone,
            phones=phones,
            website=website,
            email="",
            emails=[],
            socials=socials,
            whatsapp="",
            lat=lat,
            lon=lon,
            rating=rating,
            reviews=reviews,
            hours=hours,
            maps_url=maps_url,
        )

    def _fetch_search_page(
        self,
        query: str,
        lat: float | None = None,
        lon: float | None = None,
        zoom: int | None = None,
        page: int = 0,
    ) -> str:
        """Fetch search results HTML.

        Uses ll={lon},{lat}&z={zoom} for center point.
        Note: Yandex uses lon,lat order in ll parameter.
        """
        params: dict[str, Any] = {"text": query}

        if lat is not None and lon is not None:
            params["ll"] = f"{lon},{lat}"
        if zoom is not None:
            params["z"] = zoom
        if page > 0:
            params["page"] = page

        try:
            resp = self.client.get(SEARCH_URL, params=params)
        except httpx.RequestError as e:
            logger.warning("Yandex request error: %s", e)
            return ""

        if resp.status_code != 200:
            logger.warning("Yandex returned %d", resp.status_code)
            return ""

        return resp.text

    def collect(
        self,
        city: str,
        query: str,
        max_pages: int = 5,
        max_cards: int = 100,
        lat: float | None = None,
        lon: float | None = None,
        zoom: int | None = None,
    ) -> list[FirmCard]:
        cards: list[FirmCard] = []

        search_text = f"{query} {city}"
        html = self._fetch_search_page(search_text, lat=lat, lon=lon, zoom=zoom, page=0)
        if not html:
            logger.warning("Yandex: empty response for '%s'", search_text)
            return []

        items = self._extract_items_json(html)
        if not items:
            logger.warning(
                "Yandex: no items found for '%s'. "
                "The page JSON structure may have changed.",
                search_text,
            )
            return []

        for item in items:
            if len(cards) >= max_cards:
                break
            card = self._item_to_card(item, city, query)
            if card:
                cards.append(card)

        logger.info("Yandex collected %d cards for '%s %s'", len(cards), query, city)
        return cards

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "YandexMapsCollector":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
