"""Fake firms so the dashboard is not empty before first collect."""

from __future__ import annotations

import sqlite3

from app import db

FAKE_PHONE = "+79001234567"

_FIRMS = (
    {
        "source": "seed",
        "source_id": "demo-001",
        "name": "ООО «Пример Гео»",
        "rubric": "Геодезические работы",
        "city": "Брянск",
        "query": "геодезия",
        "address": "ул. Примерная, д. 1",
        "phone": FAKE_PHONE,
        "phones_json": '["' + FAKE_PHONE + '"]',
        "website": "https://primer-geo.example",
        "email": "info@primer-geo.example",
        "emails_json": '["info@primer-geo.example"]',
        "socials_json": "{}",
        "whatsapp": "",
        "lat": 53.2521,
        "lon": 34.3717,
        "rating": 4.5,
        "reviews": 12,
        "hours": "Пн-Пт 9:00-18:00",
        "maps_url": "https://2gis.ru/bryansk/firm/demo",
        "has_website": 1,
        "status": "new",
    },
    {
        "source": "seed",
        "source_id": "demo-002",
        "name": "ИП Иванов Фундамент",
        "rubric": "Строительство фундаментов",
        "city": "Брянск",
        "query": "фундамент",
        "address": "ул. Строительная, д. 15",
        "phone": "+79007654321",
        "phones_json": '["+79007654321"]',
        "website": "https://fundament-ivanov.example",
        "email": "fundament@example.ru",
        "emails_json": '["fundament@example.ru"]',
        "socials_json": '{"vk": "https://vk.com/example"}',
        "whatsapp": "+79007654321",
        "lat": 53.2600,
        "lon": 34.3800,
        "rating": 4.8,
        "reviews": 25,
        "hours": "Пн-Сб 8:00-20:00",
        "maps_url": "https://2gis.ru/bryansk/firm/demo2",
        "has_website": 1,
        "status": "watching",
    },
    {
        "source": "seed",
        "source_id": "demo-003",
        "name": "ООО «Сваи и Ростверки»",
        "rubric": "Свайные работы",
        "city": "Брянск",
        "query": "сваи",
        "address": "пр-т Ленина, д. 42",
        "phone": "+79005550123",
        "phones_json": '["+79005550123", "+74832123456"]',
        "website": "",
        "email": "",
        "emails_json": "[]",
        "socials_json": "{}",
        "whatsapp": "",
        "lat": 53.2450,
        "lon": 34.3650,
        "rating": 4.2,
        "reviews": 8,
        "hours": "Пн-Пт 9:00-17:00",
        "maps_url": "https://yandex.ru/maps/org/demo3",
        "has_website": 0,
        "status": "new",
    },
    {
        "source": "google",
        "source_id": "demo-google-001",
        "name": "ООО «Пример Строй»",
        "rubric": "Строительные работы",
        "city": "Брянск",
        "query": "фундамент",
        "address": "ул. Красноармейская, д. 10",
        "phone": "+79009876543",
        "phones_json": '["+79009876543"]',
        "website": "https://primer-stroy.example",
        "email": "stroy@primer.example",
        "emails_json": '["stroy@primer.example"]',
        "socials_json": "{}",
        "whatsapp": "",
        "lat": 53.2500,
        "lon": 34.3700,
        "rating": 4.6,
        "reviews": 18,
        "hours": "Пн-Сб 8:00-19:00",
        "maps_url": "https://www.google.com/maps?cid=demo",
        "has_website": 1,
        "status": "new",
    },
)


def seed_if_empty(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM firms").fetchone()
    if int(row["n"] if row["n"] is not None else 0) > 0:
        return 0

    added = 0
    for item in _FIRMS:
        _, created = db.upsert_firm(conn, item)
        if created:
            added += 1
    return added
