"""Google Maps collector via Playwright system Chrome.

No API key. Uses unofficial search endpoint:
GET https://www.google.com/search?tbm=map&q=...

Response starts with )]}\' or /*""*/ and contains nested arrays.
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from typing import Any
from urllib.parse import quote, urlencode

from app.models import FirmCard

logger = logging.getLogger(__name__)

GOOGLE_SEARCH_URL = "https://www.google.com/search"


def parse_google_maps_response(text: str) -> list[dict[str, Any]]:
    """Parse Google Maps search response.

    Response often starts with )]}\' or /*""*/.
    """
    cleaned = text
    if cleaned.startswith(")]}'"):
        cleaned = cleaned[4:]
    if cleaned.startswith("/*\"\"*/"):
        cleaned = cleaned[6:]
    cleaned = cleaned.strip()

    if not cleaned:
        return []

    try:
        outer = json.loads(cleaned)
    except json.JSONDecodeError:
        try:
            d_value = json.loads(cleaned).get("d", "[]")
            outer = json.loads(d_value)
        except (json.JSONDecodeError, AttributeError):
            logger.debug("Google: failed to parse response JSON")
            return []

    if not isinstance(outer, list) or not outer:
        return []

    try:
        items_array = outer[0][1] if outer[0] else None
        if not items_array or not isinstance(items_array, list):
            return []
        return items_array[1:21]
    except (IndexError, TypeError):
        return []


def extract_google_item(item: Any) -> dict[str, Any] | None:
    """Extract fields from Google Maps item array.

    Field indices in the nested response:
    - data[14] is the main data object
    - place_id = data[78]
    - title = data[11]
    - address = data[39]
    - phone = data[178][0][3]
    - website = data[7][0]
    - latitude = data[9][2]
    - longitude = data[9][3]
    - rating = data[4][7]
    - review_count = data[4][8]
    - categories = data[13]
    - opening_hours from data[203]
    """
    try:
        data = item[14] if item and len(item) > 14 else None
        if not data:
            return None

        def safe_get(arr: Any, *indices: int) -> Any:
            try:
                result = arr
                for idx in indices:
                    if result is None:
                        return None
                    result = result[idx]
                return result
            except (IndexError, TypeError, KeyError):
                return None

        place_id = safe_get(data, 78)
        title = safe_get(data, 11)

        if not title:
            return None

        cid = safe_get(data, 10)
        maps_url = ""
        if cid and ":" in str(cid):
            try:
                cid_int = str(int(cid.split(":")[1], 16))
                maps_url = f"https://www.google.com/maps?cid={cid_int}"
            except (ValueError, IndexError):
                pass

        address = safe_get(data, 39) or ""

        phone = safe_get(data, 178, 0, 3)

        website = safe_get(data, 7, 0)

        latitude = safe_get(data, 9, 2)
        longitude = safe_get(data, 9, 3)

        rating = safe_get(data, 4, 7)
        review_count = safe_get(data, 4, 8)

        categories_raw = safe_get(data, 13)
        categories = ""
        if isinstance(categories_raw, list):
            categories = ", ".join(str(c) for c in categories_raw if c)

        opening_hours_raw = safe_get(data, 203, 0)
        opening_hours = ""
        if isinstance(opening_hours_raw, list):
            hours_parts = []
            for day_data in opening_hours_raw:
                if isinstance(day_data, list) and len(day_data) > 3:
                    day = safe_get(day_data, 0)
                    time_str = safe_get(day_data, 3, 0, 0)
                    if day and time_str:
                        hours_parts.append(f"{day}: {time_str}")
            opening_hours = ", ".join(hours_parts)

        street = safe_get(data, 183, 1, 1)
        city = safe_get(data, 183, 1, 3)
        postal_code = safe_get(data, 183, 1, 4)

        return {
            "place_id": place_id,
            "title": title,
            "address": address,
            "street": street,
            "city": city,
            "postal_code": postal_code,
            "phone": phone,
            "website": website,
            "latitude": latitude,
            "longitude": longitude,
            "rating": rating,
            "review_count": review_count,
            "categories": categories,
            "opening_hours": opening_hours,
            "maps_url": maps_url,
        }
    except Exception as e:
        logger.debug("Google: failed to extract item: %s", e)
        return None


class GoogleMapsCollector:
    """Collector for Google Maps via Playwright system Chrome.

    No API key required. Uses unofficial search endpoint.
    """

    name = "google"

    def __init__(
        self,
        headless: bool = False,
        channel: str = "chrome",
        window_size: str = "1920,1080",
    ):
        self.headless = headless
        self.channel = channel
        self.window_size = window_size
        self._browser = None
        self._context = None
        self._pw = None

    def _sleep(self, min_sec: float = 0.5, max_sec: float = 1.0) -> None:
        time.sleep(random.uniform(min_sec, max_sec))

    def _parse_window_size(self) -> tuple[int, int]:
        try:
            parts = self.window_size.split(",")
            return int(parts[0]), int(parts[1])
        except (ValueError, IndexError):
            return 1920, 1080

    def _start_browser(self) -> bool:
        try:
            from playwright.sync_api import sync_playwright

            self._pw = sync_playwright().start()
            width, height = self._parse_window_size()

            self._browser = self._pw.chromium.launch(
                channel=self.channel,
                headless=self.headless,
                args=[f"--window-size={width},{height}"],
            )
            self._context = self._browser.new_context(
                viewport={"width": width, "height": height},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
                ),
                locale="en-US",
            )
            return True
        except Exception as e:
            if "channel" in str(e).lower() or "chrome" in str(e).lower():
                logger.error(
                    "System Chrome not available (channel='%s'). "
                    "Install Google Chrome to collect from Google Maps. Error: %s",
                    self.channel,
                    e,
                )
            else:
                logger.error("Failed to start browser for Google Maps: %s", e)
            return False

    def _stop_browser(self) -> None:
        if self._context:
            self._context.close()
            self._context = None
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._pw:
            self._pw.stop()
            self._pw = None

    def _is_consent_or_captcha(self, page) -> bool:
        """Check for consent dialogs or captcha."""
        url = page.url.lower()
        if "consent" in url or "sorry" in url:
            return True

        try:
            title = page.title().lower()
            if "captcha" in title or "unusual traffic" in title:
                return True
        except Exception:
            pass

        return False

    def _fetch_tbm_map(
        self,
        query: str,
        lat: float | None = None,
        lon: float | None = None,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Fetch results from tbm=map endpoint."""
        if not self._context:
            return []

        page = self._context.new_page()
        try:
            maps_url = f"https://www.google.com/maps/search/{quote(query)}"
            page.goto(maps_url, wait_until="domcontentloaded", timeout=30000)
            self._sleep(1.0, 2.0)

            if self._is_consent_or_captcha(page):
                logger.warning("Google: consent/captcha detected, skipping")
                return []

            params = {
                "tbm": "map",
                "q": query,
                "hl": "en",
            }

            search_url = f"{GOOGLE_SEARCH_URL}?{urlencode(params)}"

            response = page.request.get(search_url)
            if response.status != 200:
                logger.warning("Google: tbm=map returned %d", response.status)
                return []

            text = response.text()
            items = parse_google_maps_response(text)

            results = []
            for item in items:
                extracted = extract_google_item(item)
                if extracted:
                    results.append(extracted)

            return results

        except Exception as e:
            logger.warning("Google: fetch error: %s", e)
            return []
        finally:
            page.close()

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
        if not self._start_browser():
            logger.warning(
                "Google: browser not available, skipping. "
                "Dashboard still runs on seed data."
            )
            return []

        cards: list[FirmCard] = []

        try:
            search_query = f"{query} {city}"
            items = self._fetch_tbm_map(search_query, lat, lon)

            for item in items:
                if len(cards) >= max_cards:
                    break

                title = item.get("title", "")
                if not title:
                    continue

                place_id = item.get("place_id", "")
                source_id = str(place_id) if place_id else title.replace(" ", "_")

                card = FirmCard(
                    source="google",
                    source_id=source_id,
                    name=title,
                    city=city,
                    query=query,
                    address=item.get("address", ""),
                    rubric=item.get("categories", ""),
                    phone=item.get("phone", "") or "",
                    phones=[item["phone"]] if item.get("phone") else [],
                    website=item.get("website", "") or "",
                    email="",
                    emails=[],
                    socials={},
                    whatsapp="",
                    lat=item.get("latitude"),
                    lon=item.get("longitude"),
                    rating=item.get("rating"),
                    reviews=item.get("review_count"),
                    hours=item.get("opening_hours", ""),
                    maps_url=item.get("maps_url", ""),
                )
                cards.append(card)

            with_phone = sum(1 for c in cards if c.phone)
            without_phone = len(cards) - with_phone
            logger.info(
                "Google collected %d cards for '%s %s': %d with phone, %d without phone",
                len(cards),
                query,
                city,
                with_phone,
                without_phone,
            )

            if len(cards) == 0:
                logger.info(
                    "Google: zero cards may be normal from datacenter IPs or for RF queries"
                )

        finally:
            self._stop_browser()

        return cards

    def close(self) -> None:
        self._stop_browser()

    def __enter__(self) -> "GoogleMapsCollector":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
