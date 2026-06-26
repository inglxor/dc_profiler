import csv
import os
import sqlite3
from typing import Dict, Iterable


SCHEMA = """
CREATE TABLE IF NOT EXISTS roasteries (
    roastery_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT DEFAULT 'roastery',
    aliases TEXT DEFAULT '',
    website_url TEXT DEFAULT '',
    shop_url TEXT DEFAULT '',
    links_url TEXT DEFAULT '',
    dc_nicknames TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS beans (
    bean_id INTEGER PRIMARY KEY AUTOINCREMENT,
    roastery_id TEXT NOT NULL,
    name TEXT NOT NULL,
    origin_country TEXT DEFAULT '',
    origin_region TEXT DEFAULT '',
    farm TEXT DEFAULT '',
    producer TEXT DEFAULT '',
    variety TEXT DEFAULT '',
    process TEXT DEFAULT '',
    roast_level TEXT DEFAULT '',
    tasting_notes TEXT DEFAULT '',
    price TEXT DEFAULT '',
    weight TEXT DEFAULT '',
    product_url TEXT DEFAULT '',
    first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
    status TEXT DEFAULT 'active',
    UNIQUE(roastery_id, product_url),
    FOREIGN KEY(roastery_id) REFERENCES roasteries(roastery_id)
);

CREATE TABLE IF NOT EXISTS bean_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bean_id INTEGER,
    roastery_id TEXT NOT NULL,
    captured_at TEXT DEFAULT CURRENT_TIMESTAMP,
    raw_title TEXT DEFAULT '',
    raw_description TEXT DEFAULT '',
    price TEXT DEFAULT '',
    availability TEXT DEFAULT '',
    product_url TEXT DEFAULT '',
    raw_json TEXT DEFAULT '',
    FOREIGN KEY(bean_id) REFERENCES beans(bean_id),
    FOREIGN KEY(roastery_id) REFERENCES roasteries(roastery_id)
);

CREATE INDEX IF NOT EXISTS idx_beans_roastery ON beans(roastery_id);
CREATE INDEX IF NOT EXISTS idx_beans_name ON beans(name);
CREATE INDEX IF NOT EXISTS idx_snapshots_roastery ON bean_snapshots(roastery_id);
"""


ROASTERY_FIELDS = [
    "roastery_id",
    "name",
    "kind",
    "aliases",
    "website_url",
    "shop_url",
    "links_url",
    "dc_nicknames",
    "notes",
]


def connect(path: str) -> sqlite3.Connection:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(path: str) -> None:
    with connect(path) as connection:
        connection.executescript(SCHEMA)


def import_roasteries(db_path: str, csv_path: str) -> int:
    init_db(db_path)
    rows = list(read_roastery_rows(csv_path))
    with connect(db_path) as connection:
        connection.executemany(
            """
            INSERT INTO roasteries (
                roastery_id, name, kind, aliases, website_url, shop_url,
                links_url, dc_nicknames, notes
            )
            VALUES (
                :roastery_id, :name, :kind, :aliases, :website_url, :shop_url,
                :links_url, :dc_nicknames, :notes
            )
            ON CONFLICT(roastery_id) DO UPDATE SET
                name=excluded.name,
                kind=excluded.kind,
                aliases=excluded.aliases,
                website_url=excluded.website_url,
                shop_url=excluded.shop_url,
                links_url=excluded.links_url,
                dc_nicknames=excluded.dc_nicknames,
                notes=excluded.notes
            """,
            rows,
        )
    return len(rows)


def read_roastery_rows(path: str) -> Iterable[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            normalized = {field: (row.get(field, "") or "").strip() for field in ROASTERY_FIELDS}
            if normalized["roastery_id"] and normalized["name"]:
                yield normalized


def count_rows(db_path: str, table: str) -> int:
    if table not in {"roasteries", "beans", "bean_snapshots"}:
        raise ValueError("unknown table %r" % table)
    with connect(db_path) as connection:
        return int(connection.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0])
