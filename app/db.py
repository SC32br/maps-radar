"""SQLite database operations."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import config

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_schema(conn: sqlite3.Connection | None = None) -> None:
    close = False
    if conn is None:
        conn = get_connection()
        close = True
    try:
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema)
        conn.commit()
    finally:
        if close:
            conn.close()


def firm_exists(conn: sqlite3.Connection, source: str, source_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM firms WHERE source = ? AND source_id = ?",
        (source, source_id),
    ).fetchone()
    return row is not None


def firm_exists_by_alt(
    conn: sqlite3.Connection, name: str, city: str, phone: str
) -> bool:
    normalized_name = name.strip().lower()
    normalized_phone = phone.strip().replace(" ", "").replace("-", "")
    row = conn.execute(
        """SELECT 1 FROM firms 
           WHERE LOWER(TRIM(name)) = ? AND city = ? 
           AND REPLACE(REPLACE(phone, ' ', ''), '-', '') = ?""",
        (normalized_name, city, normalized_phone),
    ).fetchone()
    return row is not None


def upsert_firm(conn: sqlite3.Connection, data: dict[str, Any]) -> tuple[int, bool]:
    """Insert or update a firm. Returns (id, created)."""
    source = data["source"]
    source_id = data["source_id"]

    existing = conn.execute(
        "SELECT id FROM firms WHERE source = ? AND source_id = ?",
        (source, source_id),
    ).fetchone()

    now = _now()

    if existing:
        firm_id = existing["id"]
        updates = []
        values = []
        for key, val in data.items():
            if key not in ("source", "source_id", "created_at"):
                updates.append(f"{key} = ?")
                values.append(val)
        updates.append("updated_at = ?")
        values.append(now)
        values.append(firm_id)

        conn.execute(
            f"UPDATE firms SET {', '.join(updates)} WHERE id = ?",
            values,
        )
        conn.commit()
        return firm_id, False

    cols = list(data.keys()) + ["created_at", "updated_at"]
    placeholders = ", ".join(["?"] * len(cols))
    vals = list(data.values()) + [now, now]

    cursor = conn.execute(
        f"INSERT INTO firms ({', '.join(cols)}) VALUES ({placeholders})",
        vals,
    )
    conn.commit()
    return cursor.lastrowid, True


def update_firm_status(
    conn: sqlite3.Connection, firm_id: int, status: str, notes: str | None = None
) -> None:
    if notes is not None:
        conn.execute(
            "UPDATE firms SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
            (status, notes, _now(), firm_id),
        )
    else:
        conn.execute(
            "UPDATE firms SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), firm_id),
        )
    conn.commit()


def update_firm_enrichment(
    conn: sqlite3.Connection,
    firm_id: int,
    emails: list[str],
    socials: dict[str, str],
) -> None:
    current = conn.execute(
        "SELECT email, emails_json, socials_json FROM firms WHERE id = ?",
        (firm_id,),
    ).fetchone()
    if not current:
        return

    existing_emails = []
    if current["emails_json"]:
        try:
            existing_emails = json.loads(current["emails_json"])
        except json.JSONDecodeError:
            pass

    existing_socials = {}
    if current["socials_json"]:
        try:
            existing_socials = json.loads(current["socials_json"])
        except json.JSONDecodeError:
            pass

    merged_emails = list(dict.fromkeys(existing_emails + emails))
    merged_socials = {**existing_socials, **socials}

    email = current["email"] or (merged_emails[0] if merged_emails else "")

    conn.execute(
        """UPDATE firms SET email = ?, emails_json = ?, socials_json = ?, updated_at = ?
           WHERE id = ?""",
        (
            email,
            json.dumps(merged_emails, ensure_ascii=False),
            json.dumps(merged_socials, ensure_ascii=False),
            _now(),
            firm_id,
        ),
    )
    conn.commit()


def get_firm(conn: sqlite3.Connection, firm_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM firms WHERE id = ?", (firm_id,)).fetchone()
    return dict(row) if row else None


def list_firms(
    conn: sqlite3.Connection,
    city: str | None = None,
    query: str | None = None,
    source: str | None = None,
    has_website: bool | None = None,
    has_phone: bool | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM firms WHERE 1=1"
    params: list[Any] = []

    if city:
        sql += " AND city = ?"
        params.append(city)
    if query:
        sql += " AND query = ?"
        params.append(query)
    if source:
        sql += " AND source = ?"
        params.append(source)
    if has_website is not None:
        sql += " AND has_website = ?"
        params.append(1 if has_website else 0)
    if has_phone is not None:
        if has_phone:
            sql += " AND phone IS NOT NULL AND phone != ''"
        else:
            sql += " AND (phone IS NULL OR phone = '')"
    if status:
        sql += " AND status = ?"
        params.append(status)

    sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def count_firms(
    conn: sqlite3.Connection,
    city: str | None = None,
    query: str | None = None,
    source: str | None = None,
    has_website: bool | None = None,
    has_phone: bool | None = None,
    status: str | None = None,
) -> int:
    sql = "SELECT COUNT(*) as n FROM firms WHERE 1=1"
    params: list[Any] = []

    if city:
        sql += " AND city = ?"
        params.append(city)
    if query:
        sql += " AND query = ?"
        params.append(query)
    if source:
        sql += " AND source = ?"
        params.append(source)
    if has_website is not None:
        sql += " AND has_website = ?"
        params.append(1 if has_website else 0)
    if has_phone is not None:
        if has_phone:
            sql += " AND phone IS NOT NULL AND phone != ''"
        else:
            sql += " AND (phone IS NULL OR phone = '')"
    if status:
        sql += " AND status = ?"
        params.append(status)

    row = conn.execute(sql, params).fetchone()
    return row["n"] if row else 0


def get_firms_for_enrichment(
    conn: sqlite3.Connection, limit: int = 40
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT id, website FROM firms 
           WHERE has_website = 1 AND (email IS NULL OR email = '')
           ORDER BY created_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_filter_options(conn: sqlite3.Connection) -> dict[str, list[str]]:
    cities = [
        row["city"]
        for row in conn.execute(
            "SELECT DISTINCT city FROM firms ORDER BY city"
        ).fetchall()
    ]
    queries = [
        row["query"]
        for row in conn.execute(
            "SELECT DISTINCT query FROM firms WHERE query IS NOT NULL ORDER BY query"
        ).fetchall()
    ]
    sources = [
        row["source"]
        for row in conn.execute(
            "SELECT DISTINCT source FROM firms ORDER BY source"
        ).fetchall()
    ]
    return {"cities": cities, "queries": queries, "sources": sources}
