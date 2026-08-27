-- Maps Radar database schema.
-- Firms found on 2GIS and Yandex Maps.

CREATE TABLE IF NOT EXISTS firms (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    name TEXT NOT NULL,
    rubric TEXT,
    city TEXT NOT NULL,
    query TEXT,
    address TEXT,
    phone TEXT,
    phones_json TEXT,
    website TEXT,
    email TEXT,
    emails_json TEXT,
    socials_json TEXT,
    whatsapp TEXT,
    lat REAL,
    lon REAL,
    rating REAL,
    reviews INTEGER,
    hours TEXT,
    maps_url TEXT,
    has_website INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new',
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS idx_firms_status ON firms (status);
CREATE INDEX IF NOT EXISTS idx_firms_city ON firms (city);
CREATE INDEX IF NOT EXISTS idx_firms_query ON firms (query);
CREATE INDEX IF NOT EXISTS idx_firms_source ON firms (source);
CREATE INDEX IF NOT EXISTS idx_firms_has_website ON firms (has_website);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
