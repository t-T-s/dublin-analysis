"""SQLite schema and access for the processed caches.

The database is built offline by api/scripts/build_*.py. Routers only read it.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from dublin_analysis.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS crime (
  station_code  TEXT NOT NULL,
  station_name  TEXT NOT NULL,
  match_key     TEXT NOT NULL,
  division      TEXT,
  county        TEXT NOT NULL,
  year          INTEGER NOT NULL,
  offence_code  TEXT NOT NULL,
  offence_label TEXT NOT NULL,
  incidents     INTEGER NOT NULL,
  PRIMARY KEY (station_code, year, offence_code)
);
CREATE INDEX IF NOT EXISTS idx_crime_year   ON crime(year);
CREATE INDEX IF NOT EXISTS idx_crime_county ON crime(county, year);
CREATE INDEX IF NOT EXISTS idx_crime_key    ON crime(match_key);

CREATE TABLE IF NOT EXISTS stations (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  station_code TEXT NOT NULL,
  station_name TEXT NOT NULL,
  match_key    TEXT NOT NULL,
  county       TEXT,
  division     TEXT,
  address      TEXT,
  lat          REAL NOT NULL,
  lon          REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_stations_match_key ON stations(match_key);
CREATE INDEX IF NOT EXISTS idx_stations_county    ON stations(county);

CREATE TABLE IF NOT EXISTS rent (
  location_code   TEXT NOT NULL,
  location_label  TEXT NOT NULL,
  area_slug       TEXT NOT NULL,
  county          TEXT,
  year            INTEGER NOT NULL,
  bedrooms        TEXT NOT NULL DEFAULT '03',
  property_type   TEXT NOT NULL DEFAULT '-',
  avg_monthly_eur REAL,
  PRIMARY KEY (location_code, year, bedrooms, property_type)
);

CREATE TABLE IF NOT EXISTS geocode_cache (
  query_hash TEXT PRIMARY KEY,
  query      TEXT NOT NULL,
  response   TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.db_file
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run the api/scripts build steps (see README)."
        )
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def cursor() -> Iterator[sqlite3.Cursor]:
    conn = connect()
    try:
        yield conn.cursor()
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Create the schema. Used by the ETL, which runs before the file exists."""
    path = db_path or settings.db_file
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def is_built() -> bool:
    if not settings.db_file.exists():
        return False
    conn = sqlite3.connect(settings.db_file)
    try:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='crime'"
        ).fetchone()
        if not row:
            return False
        return conn.execute("SELECT COUNT(*) FROM crime").fetchone()[0] > 0
    finally:
        conn.close()


def get_meta(key: str) -> str | None:
    with cursor() as cur:
        row = cur.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))
