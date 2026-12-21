"""SQLite storage (WAL mode, FTS5 search). One file, no server."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path(os.environ.get("POSINEWS_DB", ROOT / "data" / "reader.db"))

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  domain TEXT NOT NULL,
  kind TEXT NOT NULL,
  country TEXT NOT NULL,
  lean_score REAL,          -- measured: trimmed mean of log P(right)/P(left) over recent articles
  lean_n INTEGER DEFAULT 0, -- articles behind the measurement
  uplift_rate REAL,         -- share of its articles classified uplifting
  loaded_rate REAL,         -- mean loaded-language probability
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS feed_state (
  url TEXT PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES sources(id),
  etag TEXT,
  last_modified TEXT,
  last_status INTEGER,
  last_fetch TEXT,
  last_items INTEGER,
  failures INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS articles (
  id TEXT PRIMARY KEY,               -- sha1 of canonical url
  source_id TEXT NOT NULL REFERENCES sources(id),
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT,
  image_url TEXT,
  published_at TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  emb BLOB,                          -- float16 event-similarity embedding (frozen MiniLM, 384) for clustering
  tone TEXT,                         -- uplifting | neutral | distressing
  tone_p TEXT,                       -- json probabilities
  impact REAL,                       -- P(uplifting) - P(distressing), -1..1
  intensity REAL,                    -- expected emotional intensity 0..3
  polarizing REAL,                   -- probability
  constructive REAL,                 -- probability
  topic TEXT,
  topic_p REAL,
  lean REAL,                         -- P(right) - P(left), -1..1
  lean_p TEXT,                       -- json {left, center, right}
  loaded REAL,                       -- probability headline uses loaded language
  loaded_terms TEXT,                 -- json list of flagged words
  clickbait REAL,
  calm_title TEXT,                   -- neutral rewrite when the headline is loaded/clickbait
  story_id TEXT,
  model_version TEXT
);
CREATE INDEX IF NOT EXISTS ix_articles_pub ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS ix_articles_story ON articles(story_id);
CREATE INDEX IF NOT EXISTS ix_articles_source ON articles(source_id, published_at DESC);

CREATE TABLE IF NOT EXISTS stories (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,               -- most central headline (calm version if needed)
  lead_article TEXT,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  n_articles INTEGER NOT NULL,
  n_sources INTEGER NOT NULL,
  left_n INTEGER, center_n INTEGER, right_n INTEGER,
  blindspot TEXT,                    -- 'left' | 'right' | NULL: side that barely covers it
  tone TEXT, impact REAL, constructive REAL, polarizing REAL,
  topic TEXT,
  coverage_gap REAL                  -- |lean spread of outlets covering it|
);
CREATE INDEX IF NOT EXISTS ix_stories_last ON stories(last_seen DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
  title, summary, content='articles', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
  INSERT INTO articles_fts(rowid, title, summary) VALUES (new.rowid, new.title, new.summary);
END;
CREATE TRIGGER IF NOT EXISTS articles_ad AFTER DELETE ON articles BEGIN
  INSERT INTO articles_fts(articles_fts, rowid, title, summary) VALUES('delete', old.rowid, old.title, old.summary);
END;

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  feeds_ok INTEGER, feeds_failed INTEGER, feeds_not_modified INTEGER,
  new_articles INTEGER, stories_touched INTEGER,
  fetch_ms INTEGER, classify_ms INTEGER, cluster_ms INTEGER,
  model_version TEXT
);

CREATE TABLE IF NOT EXISTS subscribers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  created_at TEXT NOT NULL,
  prefs TEXT
);

CREATE TABLE IF NOT EXISTS annotations (
  article_id TEXT NOT NULL,
  annotator TEXT NOT NULL,
  tone TEXT, polarizing INTEGER, constructive INTEGER, topic TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (article_id, annotator)
);
"""


def connect(path: Path | str | None = None, readonly: bool = False) -> sqlite3.Connection:
    p = Path(path or DEFAULT_DB)
    if readonly:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, check_same_thread=False)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(p, check_same_thread=False)
        con.executescript(SCHEMA)
    con.row_factory = sqlite3.Row
    if not readonly:
        _migrate(con)
    con.execute("PRAGMA busy_timeout=5000")
    return con


MIGRATIONS = {
    "sources": {"side": "TEXT", "lean_lo": "REAL", "lean_hi": "REAL", "lean_rel": "REAL"},
}


def _migrate(con: sqlite3.Connection) -> None:
    """Additive, idempotent column migrations for databases built by older versions."""
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    con.commit()


def sync_sources(con: sqlite3.Connection) -> None:
    from .feeds import SOURCES

    for s in SOURCES:
        con.execute(
            "INSERT INTO sources(id,name,domain,kind,country) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, domain=excluded.domain, "
            "kind=excluded.kind, country=excluded.country",
            (s.id, s.name, s.domain, s.kind, s.country),
        )
        for u in s.feeds:
            con.execute("INSERT OR IGNORE INTO feed_state(url, source_id) VALUES(?,?)", (u, s.id))
    # outlets dropped from the registry keep their articles (history) but stop
    # being fetched, rated or listed
    ids = [s.id for s in SOURCES]
    marks = ",".join("?" * len(ids))
    con.execute(f"DELETE FROM feed_state WHERE source_id NOT IN ({marks})", ids)
    con.execute(f"UPDATE sources SET kind='retired' WHERE id NOT IN ({marks})", ids)
    urls = [u for s in SOURCES for u in s.feeds]
    con.execute(f"DELETE FROM feed_state WHERE url NOT IN ({','.join('?' * len(urls))})", urls)
    con.commit()
