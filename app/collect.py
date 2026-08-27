"""Collect firms from map providers."""

from __future__ import annotations

import logging
from typing import Any

from app import config, db
from app.collectors import GoogleMapsCollector, TwoGisCollector, YandexMapsCollector
from app.models import FirmCard

logger = logging.getLogger(__name__)


def should_exclude(card: FirmCard, exclude_keywords: list[str]) -> bool:
    """Check if card should be excluded based on keywords in name/rubric."""
    text = f"{card.name} {card.rubric}".lower()
    for kw in exclude_keywords:
        if kw.lower() in text:
            return True
    return False


def run_collect() -> dict[str, Any]:
    """Run collection from all configured providers."""
    cfg = config.get_config()

    city = cfg.get("city", "Брянск")
    lat = cfg.get("lat")
    lon = cfg.get("lon")
    zoom = cfg.get("zoom")
    queries = cfg.get("queries", ["геодезия"])
    providers = cfg.get("providers", ["2gis", "yandex", "google"])
    browser_cfg = cfg.get("browser", {})
    collect_cfg = cfg.get("collect", {})
    exclude_keywords = cfg.get("exclude_keywords", [])

    headless = browser_cfg.get("headless", False)
    channel = browser_cfg.get("channel", "chrome")
    window_size = browser_cfg.get("window_size", "1920,1080")

    max_pages = collect_cfg.get("max_pages", 5)
    max_cards = collect_cfg.get("max_cards", 200)

    stats: dict[str, Any] = {
        "city": city,
        "queries": queries,
        "providers": providers,
        "collected": 0,
        "new": 0,
        "updated": 0,
        "skipped": 0,
        "excluded": 0,
    }

    conn = db.get_connection()
    db.init_schema(conn)

    collectors = []
    if "2gis" in providers:
        collectors.append(
            TwoGisCollector(
                headless=headless,
                channel=channel,
                window_size=window_size,
            )
        )
    if "yandex" in providers:
        collectors.append(YandexMapsCollector())
    if "google" in providers:
        collectors.append(
            GoogleMapsCollector(
                headless=headless,
                channel=channel,
                window_size=window_size,
            )
        )

    try:
        for query in queries:
            for collector in collectors:
                logger.info(
                    "Collecting %s for '%s %s'", collector.name, query, city
                )

                try:
                    if collector.name == "yandex":
                        cards = collector.collect(
                            city=city,
                            query=query,
                            max_pages=max_pages,
                            max_cards=max_cards,
                            lat=lat,
                            lon=lon,
                            zoom=zoom,
                        )
                    elif collector.name in ("2gis", "google"):
                        cards = collector.collect(
                            city=city,
                            query=query,
                            max_pages=max_pages,
                            max_cards=max_cards,
                        )
                    else:
                        cards = collector.collect(
                            city=city,
                            query=query,
                            max_pages=max_pages,
                            max_cards=max_cards,
                        )
                except Exception as e:
                    logger.error(
                        "Collector %s failed for '%s %s': %s",
                        collector.name,
                        query,
                        city,
                        e,
                    )
                    continue

                for card in cards:
                    stats["collected"] += 1

                    if should_exclude(card, exclude_keywords):
                        stats["excluded"] += 1
                        continue

                    if db.firm_exists(conn, card.source, card.source_id):
                        stats["skipped"] += 1
                        continue

                    if card.phone and db.firm_exists_by_alt(
                        conn, card.name, card.city, card.phone
                    ):
                        stats["skipped"] += 1
                        continue

                    row = card.to_db_row()
                    _, created = db.upsert_firm(conn, row)
                    if created:
                        stats["new"] += 1
                    else:
                        stats["updated"] += 1
    finally:
        for collector in collectors:
            collector.close()
        conn.close()

    logger.info(
        "Collection complete: %d collected, %d new, %d updated, %d skipped, %d excluded",
        stats["collected"],
        stats["new"],
        stats["updated"],
        stats["skipped"],
        stats["excluded"],
    )

    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_collect()
