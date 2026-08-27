"""Map data collectors.

Three providers, ZERO map API keys:
- 2GIS: Playwright system Chrome, parse initialState JSON
- Yandex Maps: HTTP, parse embedded JSON (requestQuery + items)
- Google Maps: Playwright system Chrome, tbm=map endpoint

No Catalog API, no Places API, no public website keys.
"""

from app.collectors.base import Collector
from app.collectors.google import GoogleMapsCollector
from app.collectors.twogis import TwoGisCollector
from app.collectors.yandex import YandexMapsCollector

__all__ = ["Collector", "GoogleMapsCollector", "TwoGisCollector", "YandexMapsCollector"]
