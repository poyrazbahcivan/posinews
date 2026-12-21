"""Safe local thumbnail cache for RSS news photography.

Downloads public https:// image_url values from data/reader.db with SSRF checks
(rejects loopback/private/link-local IPs), validates image decoding via Pillow,
center-crops to 800x450 (16:9), and stores compressed WebP files under data/thumbs/.
Serves locally from /thumbs/<sha1>.webp so img-src 'self' stays airtight and zero
third-party tracking beacons fire in readers' browsers.

  python -m posinews.thumbs --limit 250
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ipaddress
import socket
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageOps

from . import db

THUMBS_DIR = db.ROOT / "data" / "thumbs"
MAX_BYTES = 4 * 1024 * 1024
OUT_W, OUT_H = 800, 450
UA = {"User-Agent": "Mozilla/5.0 (compatible; PosiNewsBot/2.0; +https://posi.poyraz.us)"}


def thumb_key(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def thumb_path(url: str) -> Path:
    return THUMBS_DIR / f"{thumb_key(url)}.webp"


def thumb_url_for(url: str | None) -> str | None:
    if not url or not url.startswith("https://"):
        return None
    p = thumb_path(url)
    return f"/thumbs/{p.name}" if p.exists() else None


def _is_public_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname
    if host.lower() in ("localhost",):
        return False
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False
    return True


def fetch_one(url: str, timeout: float = 8.0) -> str:
    dest = thumb_path(url)
    if dest.exists() and dest.stat().st_size > 1000:
        return "cached"
    if not _is_public_host(url):
        return "blocked_host"
    try:
        with httpx.Client(follow_redirects=True, max_redirects=3, timeout=timeout, headers=UA) as client:
            with client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return f"http_{resp.status_code}"
                ctype = (resp.headers.get("content-type") or "").lower()
                if ctype and "image" not in ctype and "octet-stream" not in ctype:
                    return "not_image"
                buf = bytearray()
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_BYTES:
                        return "too_large"
        with Image.open(io.BytesIO(buf)) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            if w < 240 or h < 140:
                return "too_small"
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            elif im.mode == "RGBA":
                bg = Image.new("RGB", im.size, (247, 248, 246))
                bg.paste(im, mask=im.split()[3])
                im = bg
            cropped = ImageOps.fit(im, (OUT_W, OUT_H), method=Image.Resampling.LANCZOS)
            tmp = dest.with_suffix(".tmp")
            cropped.save(tmp, format="WEBP", quality=82, method=4)
            tmp.replace(dest)
        return "ok"
    except Exception:
        return "error"


def sync_thumbs(db_path: Path | None = None, limit: int = 260, workers: int = 8) -> dict:
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    con = db.connect(path=db_path, readonly=True)
    # Prioritize multi-source lead stories and uplifting stories first so the front page is rich with photos
    rows = con.execute(
        """SELECT a.image_url, s.n_sources, s.tone, s.last_seen
           FROM articles a
           LEFT JOIN stories s ON s.id = a.story_id
           WHERE a.image_url IS NOT NULL AND a.image_url LIKE 'https://%'
           ORDER BY COALESCE(s.n_sources, 1) DESC, (CASE WHEN a.tone='uplifting' THEN 1 ELSE 0 END) DESC, a.published_at DESC"""
    ).fetchall()
    con.close()

    urls: list[str] = []
    seen = set()
    for r in rows:
        u = r["image_url"]
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
            if len(urls) >= limit:
                break

    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch_one, u) for u in urls]
        for f in as_completed(futs):
            res = f.result()
            counts[res] = counts.get(res, 0) + 1
    return {"requested": len(urls), "counts": counts}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=260)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    res = sync_thumbs(limit=a.limit, workers=a.workers)
    print(res, flush=True)


if __name__ == "__main__":
    main()
