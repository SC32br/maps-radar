"""2GIS collector via Playwright system Chrome.

No API key. Parses page initialState JSON.
Uses system Chrome (channel="chrome"), not bundled Chromium.

Search listing HTML has no phones. Must open firm card pages and
extract from contact_groups in initialState.
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from typing import Any
from urllib.parse import quote

from app.models import FirmCard

logger = logging.getLogger(__name__)

INITIAL_STATE_PATTERN = re.compile(
    r"var\s+initialState\s*=\s*JSON\.parse\('(\{[\s\S]*?\})'\)\s*;"
)


def parse_initial_state(html: str) -> dict[str, Any] | None:
    """Parse initialState JSON from 2GIS page HTML."""
    match = INITIAL_STATE_PATTERN.search(html)
    if not match:
        return None

    content = match.group(1)
    content = content.replace('\\"', '"')
    content = content.replace("\\n", "\n")
    content = content.replace("\\r", "\r")
    content = content.replace("\\t", "\t")

    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        logger.warning("2GIS: JSON parse error: %s", e)
        return None


def extract_firm_ids_from_state(state: dict[str, Any]) -> list[str]:
    """Extract firm IDs from initialState entity profiles."""
    entity = state.get("data", {}).get("entity", {})
    profile = entity.get("profile", {})
    return list(profile.keys())


def extract_firm_from_state(
    state: dict[str, Any], firm_id: str, city: str, query: str, maps_url: str
) -> FirmCard | None:
    """Extract firm data from initialState profile."""
    profiles = state.get("data", {}).get("entity", {}).get("profile", {})
    profile = profiles.get(firm_id)
    if not profile:
        return None

    data = profile.get("data", {})
    if not data:
        return None

    name = data.get("name", "")
    if not name:
        return None

    address = data.get("address_name", "")

    point = data.get("point", {})
    lat = point.get("lat")
    lon = point.get("lon")

    reviews = data.get("reviews", {})
    rating = reviews.get("general_rating") or reviews.get("rating")
    review_count = reviews.get("general_review_count") or reviews.get("review_count")

    rubrics = data.get("rubrics", [])
    rubric = rubrics[0].get("name", "") if rubrics else ""

    contacts = extract_contacts(data.get("contact_groups", []))
    hours = extract_schedule(data.get("schedule", {}))

    return FirmCard(
        source="2gis",
        source_id=str(firm_id),
        name=name,
        city=city,
        query=query,
        address=address,
        rubric=rubric,
        phone=contacts["phone"],
        phones=contacts["phones"],
        website=contacts["website"],
        email=contacts["email"],
        emails=contacts["emails"],
        socials=contacts["socials"],
        whatsapp=contacts["whatsapp"],
        lat=lat,
        lon=lon,
        rating=rating,
        reviews=review_count,
        hours=hours,
        maps_url=maps_url,
    )


def extract_contacts(contact_groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract contacts from contact_groups array."""
    result: dict[str, Any] = {
        "phone": "",
        "phones": [],
        "website": "",
        "email": "",
        "emails": [],
        "whatsapp": "",
        "socials": {},
    }

    for group in contact_groups:
        contacts = group.get("contacts", [])
        for contact in contacts:
            ctype = contact.get("type", "")
            value = contact.get("text", "") or contact.get("value", "")
            if not value:
                continue

            if ctype == "phone":
                if not result["phone"]:
                    result["phone"] = value
                if value not in result["phones"]:
                    result["phones"].append(value)
            elif ctype == "website":
                if not result["website"]:
                    result["website"] = value
            elif ctype == "email":
                if not result["email"]:
                    result["email"] = value
                if value not in result["emails"]:
                    result["emails"].append(value)
            elif ctype == "whatsapp":
                if not result["whatsapp"]:
                    result["whatsapp"] = value
            elif ctype in ("vkontakte", "telegram", "instagram", "vk", "tg"):
                result["socials"][ctype] = value

    return result


def extract_schedule(schedule: dict[str, Any]) -> str:
    """Extract working hours from schedule."""
    if not schedule:
        return ""

    hours_parts = []
    for day, day_schedule in schedule.items():
        if isinstance(day_schedule, dict):
            working_hours = day_schedule.get("working_hours", [])
            if working_hours:
                first = working_hours[0]
                from_time = first.get("from", "")
                to_time = first.get("to", "")
                if from_time and to_time:
                    hours_parts.append(f"{day}: {from_time}-{to_time}")

    return ", ".join(hours_parts)


class TwoGisCollector:
    """Collector for 2GIS via Playwright system Chrome.

    No API key required. Parses initialState from page HTML.
    """

    name = "2gis"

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

    def _sleep(self, min_sec: float = 0.35, max_sec: float = 0.8) -> None:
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
            )
            return True
        except Exception as e:
            if "channel" in str(e).lower() or "chrome" in str(e).lower():
                logger.error(
                    "System Chrome not available (channel='%s'). "
                    "Install Google Chrome to collect from 2GIS. Error: %s",
                    self.channel,
                    e,
                )
            else:
                logger.error("Failed to start browser for 2GIS: %s", e)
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

    def _is_antibot(self, url: str, title: str) -> bool:
        if "/museum" in url:
            return True
        if "captcha" in title.lower() or "robot" in title.lower():
            return True
        return False

    def _fetch_firm_card(self, firm_id: str, region: str = "") -> FirmCard | None:
        """Fetch and parse a single firm card page."""
        if not self._context:
            return None

        if region:
            url = f"https://2gis.ru/{region}/firm/{firm_id}"
        else:
            url = f"https://2gis.ru/firm/{firm_id}"

        page = self._context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            self._sleep(0.5, 1.0)

            if self._is_antibot(page.url, page.title()):
                logger.warning("2GIS: antibot detected, stopping")
                return None

            html = page.content()
            state = parse_initial_state(html)
            if not state:
                return None

            return state, url
        except Exception as e:
            logger.debug("2GIS: failed to fetch firm %s: %s", firm_id, e)
            return None
        finally:
            page.close()

    def collect(
        self, city: str, query: str, max_pages: int = 5, max_cards: int = 100
    ) -> list[FirmCard]:
        if not self._start_browser():
            logger.warning(
                "2GIS: browser not available, skipping. "
                "Dashboard still runs on seed data."
            )
            return []

        cards: list[FirmCard] = []
        seen_ids: set[str] = set()

        try:
            search_term = f"{query} {city}"
            encoded = quote(search_term)
            search_url = f"https://2gis.ru/search/{encoded}"

            page = self._context.new_page()
            try:
                page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
                self._sleep(1.0, 2.0)

                if self._is_antibot(page.url, page.title()):
                    logger.warning("2GIS: antibot on search page, stopping")
                    return cards

                region = ""
                url_parts = page.url.split("/")
                for i, part in enumerate(url_parts):
                    if part == "2gis.ru" and i + 1 < len(url_parts):
                        region = url_parts[i + 1]
                        break

                for scroll_i in range(max_pages * 2):
                    if len(seen_ids) >= max_cards:
                        break

                    firm_links = page.query_selector_all('a[href*="/firm/"]')
                    for link in firm_links:
                        href = link.get_attribute("href")
                        if not href:
                            continue

                        match = re.search(r"/firm/(\d+)", href)
                        if match:
                            firm_id = match.group(1)
                            if firm_id not in seen_ids:
                                seen_ids.add(firm_id)

                        if len(seen_ids) >= max_cards:
                            break

                    page.evaluate("window.scrollBy(0, 500)")
                    self._sleep()

            finally:
                page.close()

            logger.info(
                "2GIS: found %d firm IDs for '%s %s'", len(seen_ids), query, city
            )

            for firm_id in list(seen_ids)[:max_cards]:
                result = self._fetch_firm_card(firm_id, region)
                if result is None:
                    continue

                state, maps_url = result
                card = extract_firm_from_state(state, firm_id, city, query, maps_url)
                if card:
                    cards.append(card)

                self._sleep()

            with_phone = sum(1 for c in cards if c.phone)
            without_phone = len(cards) - with_phone
            logger.info(
                "2GIS collected %d cards for '%s %s': %d with phone, %d without phone",
                len(cards),
                query,
                city,
                with_phone,
                without_phone,
            )

        finally:
            self._stop_browser()

        return cards

    def close(self) -> None:
        self._stop_browser()

    def __enter__(self) -> "TwoGisCollector":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
