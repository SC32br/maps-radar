"""Load settings from .env and config.yaml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _req(name: str, default: str | None = None) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        if default is not None:
            return default
        raise RuntimeError(f"Missing required env var: {name}")
    return value


def _opt(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _idna_host(host: str) -> str:
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


SITE_HOST = _req("SITE_HOST", "localhost")
APP_BIND = _opt("APP_BIND", "127.0.0.1")
APP_PORT = _int("APP_PORT", 8000)
DASHBOARD_LOGIN = _req("DASHBOARD_LOGIN", "admin")
DASHBOARD_PASSWORD = _req("DASHBOARD_PASSWORD", "changeme")
SESSION_SECRET = _req("SESSION_SECRET", "dev-secret-change-in-production")
SESSION_COOKIE_NAME = _opt("SESSION_COOKIE_NAME", "maps_session")
SESSION_HOURS = _int("SESSION_HOURS", 12)
SESSION_HTTPS_ONLY = _bool("SESSION_HTTPS_ONLY", False)

DATA_DIR = Path(_opt("DATA_DIR", str(ROOT / "data"))).expanduser()
DB_PATH = DATA_DIR / "maps.db"
CONFIG_PATH = ROOT / "config.yaml"

_raw_hosts = [
    item.strip()
    for item in _opt("TRUSTED_HOSTS", SITE_HOST).split(",")
    if item.strip()
]
TRUSTED_HOSTS: list[str] = []
for _host in _raw_hosts:
    if _host not in TRUSTED_HOSTS:
        TRUSTED_HOSTS.append(_host)
    _ascii = _idna_host(_host)
    if _ascii not in TRUSTED_HOSTS:
        TRUSTED_HOSTS.append(_ascii)


def load_yaml_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_config() -> dict[str, Any]:
    cfg = load_yaml_config()
    defaults = {
        "city": "Брянск",
        "lat": 53.2434,
        "lon": 34.3640,
        "zoom": 13,
        "queries": ["геодезия", "фундамент", "сваи"],
        "providers": ["2gis", "yandex", "google"],
        "browser": {
            "headless": False,
            "channel": "chrome",
            "window_size": "1920,1080",
        },
        "collect": {
            "sleep_sec": 0.5,
            "max_pages": 5,
            "max_cards": 200,
            "max_sites": 40,
        },
        "exclude_keywords": [],
    }
    for key, val in defaults.items():
        if key not in cfg:
            cfg[key] = val
    return cfg
