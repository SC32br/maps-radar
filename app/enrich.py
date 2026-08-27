"""Website enrichment: extract emails and socials from firm websites."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app import config, db
from app.models import EnrichResult

logger = logging.getLogger(__name__)

EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
)

SOCIAL_PATTERNS = {
    "vk": re.compile(r"https?://(?:www\.)?vk\.com/[a-zA-Z0-9._-]+"),
    "telegram": re.compile(r"https?://(?:www\.)?t\.me/[a-zA-Z0-9._-]+"),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[a-zA-Z0-9._-]+"),
    "facebook": re.compile(r"https?://(?:www\.)?facebook\.com/[a-zA-Z0-9._-]+"),
    "youtube": re.compile(r"https?://(?:www\.)?youtube\.com/[a-zA-Z0-9._@-]+"),
    "ok": re.compile(r"https?://(?:www\.)?ok\.ru/[a-zA-Z0-9._-]+"),
}

FALSE_POSITIVE_DOMAINS = {
    "example.com",
    "example.ru",
    "sentry.io",
    "wix.com",
    "wixsite.com",
    "google.com",
    "yandex.ru",
    "2gis.ru",
    "placeholder.com",
    "test.com",
    "localhost",
}

FALSE_POSITIVE_PREFIXES = {
    "noreply@",
    "no-reply@",
    "postmaster@",
    "mailer@",
    "webmaster@",
    "support@wix",
    "info@example",
    "test@",
}

CONTACT_PATHS = ["/", "/contacts", "/kontakty", "/about", "/o-nas", "/contact"]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


def _is_false_positive_email(email: str) -> bool:
    email_lower = email.lower()
    domain = email_lower.split("@")[-1] if "@" in email_lower else ""

    if domain in FALSE_POSITIVE_DOMAINS:
        return True

    for prefix in FALSE_POSITIVE_PREFIXES:
        if email_lower.startswith(prefix):
            return True

    return False


def _extract_emails(text: str) -> list[str]:
    matches = EMAIL_PATTERN.findall(text)
    seen = set()
    result = []
    for email in matches:
        email_lower = email.lower()
        if email_lower in seen:
            continue
        if _is_false_positive_email(email_lower):
            continue
        seen.add(email_lower)
        result.append(email)
    return result


def _extract_socials(text: str) -> dict[str, str]:
    result = {}
    for name, pattern in SOCIAL_PATTERNS.items():
        match = pattern.search(text)
        if match:
            result[name] = match.group(0)
    return result


def _fetch_page(client: httpx.Client, url: str) -> str:
    try:
        resp = client.get(url)
        if resp.status_code == 200:
            return resp.text
    except httpx.RequestError as e:
        logger.debug("Failed to fetch %s: %s", url, e)
    return ""


def enrich_firm(client: httpx.Client, website: str) -> tuple[list[str], dict[str, str]]:
    """Fetch website and extract emails/socials."""
    all_emails: list[str] = []
    all_socials: dict[str, str] = {}

    parsed = urlparse(website)
    if not parsed.scheme:
        website = "https://" + website

    base_url = website.rstrip("/")
    pages_fetched = 0
    max_pages = 3

    for path in CONTACT_PATHS:
        if pages_fetched >= max_pages:
            break

        url = urljoin(base_url + "/", path.lstrip("/"))
        html = _fetch_page(client, url)
        if not html:
            continue

        pages_fetched += 1

        emails = _extract_emails(html)
        for email in emails:
            if email not in all_emails:
                all_emails.append(email)

        socials = _extract_socials(html)
        for name, href in socials.items():
            if name not in all_socials:
                all_socials[name] = href

    return all_emails, all_socials


def run_enrichment(max_sites: int | None = None) -> list[EnrichResult]:
    """Run enrichment on firms with websites but no email."""
    cfg = config.get_config()
    if max_sites is None:
        max_sites = cfg.get("collect", {}).get("max_sites", 40)

    conn = db.get_connection()
    try:
        db.init_schema(conn)
        firms = db.get_firms_for_enrichment(conn, limit=max_sites)
    finally:
        conn.close()

    if not firms:
        logger.info("No firms to enrich")
        return []

    results: list[EnrichResult] = []

    with httpx.Client(
        timeout=12.0,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    ) as client:
        for firm in firms:
            firm_id = firm["id"]
            website = firm["website"]

            if not website:
                continue

            logger.info("Enriching firm %d: %s", firm_id, website)

            try:
                emails, socials = enrich_firm(client, website)
            except Exception as e:
                logger.warning("Enrichment failed for %s: %s", website, e)
                continue

            if emails or socials:
                conn = db.get_connection()
                try:
                    db.update_firm_enrichment(conn, firm_id, emails, socials)
                finally:
                    conn.close()

                results.append(EnrichResult(firm_id=firm_id, emails=emails, socials=socials))
                logger.info("Enriched firm %d: %d emails, %d socials", firm_id, len(emails), len(socials))

    logger.info("Enrichment complete: %d firms updated", len(results))
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_enrichment()
