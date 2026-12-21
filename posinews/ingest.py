"""RSS ingestion: concurrent, polite (conditional GET), normalised.

Feed content is untrusted text. It is parsed and stored as plain strings only;
nothing from a feed is ever executed, fetched further, or used as a path.
"""
from __future__ import annotations

import asyncio
import calendar
import hashlib
import html
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

from .feeds import SOURCES

UA = "PosiNewsBot/2.0 (RSS reader; respects ETag/Last-Modified)"
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
TRACKING = re.compile(r"^(utm_|fbclid|gclid|cmpid|ocid|taid|mc_|ref$|smid|cid$|rss$|traffic_source)")


@dataclass
class Item:
    id: str
    source_id: str
    url: str
    title: str
    summary: str
    image_url: str | None
    published_at: str


def clean_text(s: str | None, limit: int = 600) -> str:
    s = html.unescape(TAG.sub(" ", s or ""))
    s = WS.sub(" ", s).strip()
    # feeds often append "The post X appeared first on Y."
    s = re.sub(r"\s*The post .{0,200} appeared first on .{0,80}\.?$", "", s)
    s = re.sub(r"\s*(Continue reading|Read more)\.*\s*$", "", s, flags=re.I)
    return s[:limit].rstrip()


def canonical_url(u: str) -> str:
    p = urlsplit(u.strip())
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=False) if not TRACKING.match(k.lower())]
    host = p.netloc.lower().removeprefix("www.")
    return urlunsplit(("https", host, p.path.rstrip("/") or "/", urlencode(q), ""))


def article_id(url: str) -> str:
    return hashlib.sha1(canonical_url(url).encode()).hexdigest()[:20]


def _image(e) -> str | None:
    for key in ("media_content", "media_thumbnail"):
        for m in e.get(key) or []:
            u = m.get("url")
            if u and u.startswith("https://"):
                return u
    for l in e.get("links") or []:
        if l.get("rel") == "enclosure" and str(l.get("type", "")).startswith("image") and l.get("href", "").startswith("https://"):
            return l["href"]
    return None


def _published(e, now: datetime) -> str:
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            dt = datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
            # clamp feeds that publish future timestamps
            return min(dt, now).isoformat(timespec="seconds")
    return ""


def parse_feed(source_id: str, content: bytes, now: datetime | None = None) -> list[Item]:
    now = now or datetime.now(timezone.utc)
    f = feedparser.parse(content)
    out = []
    for e in f.entries:
        link = e.get("link") or ""
        title = clean_text(e.get("title"), 300)
        if not re.match(r"^https?://[a-z0-9.-]+(?::[0-9]+)?(?:/|$)", link, re.I) or len(title) < 12:
            continue
        if re.search(r"\b(promo code|bonus code|sportsbook promo)\b", title, re.I):
            continue
        summary = clean_text(e.get("summary") or e.get("description"))
        if summary.lower() == title.lower():
            summary = ""
        stamp = _published(e, now)
        if stamp:
            out.append(Item(article_id(link), source_id, link, title, summary, _image(e), stamp))
    return out


async def _fetch(client: httpx.AsyncClient, url: str, state: dict) -> tuple[str, int, bytes, dict]:
    headers = {}
    if state.get("etag"):
        headers["If-None-Match"] = state["etag"]
    if state.get("last_modified"):
        headers["If-Modified-Since"] = state["last_modified"]
    try:
        r = await client.get(url, headers=headers, timeout=20, follow_redirects=True)
        meta = {"etag": r.headers.get("etag"), "last_modified": r.headers.get("last-modified")}
        return url, r.status_code, r.content if r.status_code == 200 else b"", meta
    except httpx.HTTPError:
        return url, 0, b"", {}


async def fetch_all(con: sqlite3.Connection | None = None, concurrency: int = 12) -> tuple[list[Item], dict]:
    states = {}
    if con is not None:
        states = {r["url"]: dict(r) for r in con.execute("SELECT * FROM feed_state")}
    jobs = [(s.id, u) for s in SOURCES for u in s.feeds]
    sem = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(headers={"User-Agent": UA}, http2=False) as client:

        async def one(sid, u):
            async with sem:
                return sid, await _fetch(client, u, states.get(u, {}))

        results = await asyncio.gather(*(one(sid, u) for sid, u in jobs))
    now = datetime.now(timezone.utc)
    items: dict[str, Item] = {}
    stats = {"ok": 0, "failed": 0, "not_modified": 0}
    for sid, (url, status, body, meta) in results:
        if status == 200:
            stats["ok"] += 1
            parsed = parse_feed(sid, body, now)
            for it in parsed:
                items.setdefault(it.id, it)
        elif status == 304:
            stats["not_modified"] += 1
            parsed = []
        else:
            stats["failed"] += 1
            parsed = []
        if con is not None:
            con.execute(
                "UPDATE feed_state SET last_status=?, last_fetch=?, last_items=?, "
                "etag=COALESCE(?, etag), last_modified=COALESCE(?, last_modified), "
                "failures=CASE WHEN ? IN (200,304) THEN 0 ELSE failures+1 END WHERE url=?",
                (status, now.isoformat(timespec="seconds"), len(parsed), meta.get("etag"), meta.get("last_modified"), status, url),
            )
    if con is not None:
        con.commit()
    return list(items.values()), stats


def fetch_all_sync(con=None):
    return asyncio.run(fetch_all(con))
