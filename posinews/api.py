"""PosiNews v2 local API and static reader server.

Serves the web application plus versioned /v1/* endpoints for reading and B2B
brand-suitability scoring. Runs fully locally with zero outbound requests.
Never fetches URLs supplied by a user or an RSS feed.
"""
from __future__ import annotations

import hmac
import json
import math
import os
import re
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import db
from .export import render_digest_html, render_digest_txt, render_digest_xml, build_edition, build_meta
from .ingest import article_id
from .ml.analyze import Analyzer
from .ml.calm import Calm
from .pipeline import LEAN_MIN_N, STORY_RULE, STORY_SIM, side_of
from .summarize import framing_diff, summarize_story
from .thumbs import THUMBS_DIR, thumb_url_for

app = FastAPI(
    title="PosiNews v2 API",
    version="2.0.0",
    description="Local emotional-impact, perspective-balance, and brand-suitability API for news headlines.",
    openapi_url="/openapi.json",
    docs_url=None,
    redoc_url=None,
)
_default_hosts = ["posi.poyraz.us", "127.0.0.1", "localhost", "testserver"]
_extra_hosts = [h.strip() for h in os.environ.get("POSINEWS_ALLOWED_HOSTS", "").split(",") if h.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_default_hosts + _extra_hosts)

root = db.ROOT
assets = root / "web/out"


@app.middleware("http")
async def secure(req, call_next):
    resp = await call_next(req)
    resp.headers.update({
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "worker-src 'self' blob:; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        ),
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    })
    p = req.url.path
    if p.startswith("/assets/") and p.endswith((".onnx", ".wasm", ".json")):
        resp.headers["Cache-Control"] = "no-cache"
    elif p.startswith("/thumbs/") or p.endswith((".woff2", ".ttf")):
        resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


def _require_local_or_key(req: Request) -> None:
    """Prevent public internet visitors from using server CPU on server-side ML."""
    expected = os.environ.get("POSINEWS_API_KEY", "")
    supplied = req.headers.get("x-api-key", "")
    if expected and supplied and hmac.compare_digest(supplied, expected):
        return
    is_proxied = bool(req.headers.get("cf-connecting-ip") or req.headers.get("x-forwarded-for"))
    client_host = req.client.host if req.client else ""
    if is_proxied or client_host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(
            403,
            "Server-side inference is disabled on public traffic. Use the in-browser WASM analyzer or provide a valid X-API-Key.",
        )


def _safe_url(u: str | None) -> str:
    if u and u.startswith(("https://", "http://")):
        return u
    return "#"


def rows(sql: str, args=()) -> list[dict]:
    with closing(db.connect(readonly=True)) as con:
        return [dict(x) for x in con.execute(sql, args)]


def _read_json(p: Path, default=None):
    if p.exists():
        return json.loads(p.read_text())
    return {} if default is None else default


def _entropy(probs: dict[str, float]) -> float:
    vals = [max(float(v), 1e-12) for v in probs.values()]
    s = sum(vals)
    vals = [v / s for v in vals]
    h = -sum(v * math.log(v) for v in vals)
    return round(h / max(math.log(len(vals)), 1.0), 4)


def select(
    *,
    mode: str = "balanced",
    topic: str = "",
    tone: str = "",
    lean: str = "",
    q: str = "",
    source: str = "",
    offset: int = 0,
    limit: int = 12,
    ids: str = "",
    sort: str = "edition",
    days: int = 7,
    mute: str = "",
) -> list[dict]:
    where = ["1"]
    args: list = []
    if ids:
        keys = [k for k in ids.split(",")[:150] if re.fullmatch(r"s_[a-f0-9]{12}", k)]
        if not keys:
            return []
        where.append("s.id IN (" + ",".join("?" * len(keys)) + ")")
        args += keys
    else:
        where.append("julianday(s.last_seen) >= (SELECT julianday(max(last_seen)) FROM stories) - ?")
        args.append(days)
    if mute and not topic and not ids:
        hidden = mute.split(",")[:20]
        where.append("s.topic NOT IN (" + ",".join("?" * len(hidden)) + ")")
        args.extend(hidden)
    for col, val in (("s.topic", topic), ("s.tone", tone)):
        if val:
            where.append(f"{col} = ?")
            args.append(val)
    if source:
        where.append("s.id IN (SELECT story_id FROM articles WHERE source_id = ?)")
        args.append(source)
    if lean in ("left", "center", "right"):
        where.append(f"s.{lean}_n > 0")
    if mode == "uplifting":
        where.append("s.tone = 'uplifting' AND a.loaded < 0.55 AND a.clickbait < 0.65")
    elif mode == "balanced":
        where.append("s.impact > -0.65 AND s.polarizing < 0.85 AND a.loaded < 0.60 AND a.clickbait < 0.70")
    elif mode == "solutions":
        where.append("s.constructive >= 0.5")
    elif mode == "gaps":
        where.append("s.blindspot IS NOT NULL")
    elif mode == "compare":
        where.append("s.n_sources >= 2")
    words = re.findall(r"\w+", q)[:12]
    if words:
        where.append(
            "s.id IN (SELECT story_id FROM articles WHERE rowid IN "
            "(SELECT rowid FROM articles_fts WHERE articles_fts MATCH ?))"
        )
        args.append(" AND ".join('"' + w + '"' for w in words))

    order = {
        "latest": "s.last_seen",
        "coverage": "s.n_sources",
        "edition": (
            "julianday(s.last_seen) + min(s.n_sources - 1, 5) * 0.08 + "
            "s.impact * 0.27 + s.constructive * 0.32 - a.loaded * 0.38 - a.clickbait * 0.35"
        ),
    }.get(sort, "s.last_seen")

    res = rows(
        f"""SELECT s.*, a.title AS original, a.summary, a.calm_title, a.url, a.source_id,
                   a.image_url, o.name AS publisher, a.loaded, a.clickbait, a.intensity
            FROM stories s
            JOIN articles a ON s.lead_article = a.id
            JOIN sources o ON o.id = a.source_id
            WHERE {' AND '.join(where)}
            ORDER BY {order} DESC, s.last_seen DESC, s.id
            LIMIT ? OFFSET ?""",
        [*args, limit, offset],
    )
    missing_ids = []
    for r in res:
        r["url"] = _safe_url(r.get("url"))
        t_url = thumb_url_for(r.get("image_url"))
        r["thumb_url"] = t_url
        if not t_url:
            missing_ids.append(r["id"])
        r["coverage"] = {
            "left": int(r.get("left_n") or 0),
            "center": int(r.get("center_n") or 0),
            "right": int(r.get("right_n") or 0),
        }
    if missing_ids:
        alt_rows = rows(
            f"SELECT story_id, image_url FROM articles WHERE story_id IN ({','.join('?' * len(missing_ids))}) AND image_url LIKE 'https://%'",
            missing_ids,
        )
        alt_map = {}
        for ar in alt_rows:
            if ar["story_id"] not in alt_map:
                tu = thumb_url_for(ar["image_url"])
                if tu:
                    alt_map[ar["story_id"]] = tu
        for r in res:
            if not r["thumb_url"] and r["id"] in alt_map:
                r["thumb_url"] = alt_map[r["id"]]
    return res


@app.get("/healthz")
def healthz():
    return {"ok": True, "model": build_meta()["model_version"]}


@app.get("/feed")
@app.get("/stories")
@app.get("/v1/stories")
def feed(
    mode: Literal["balanced", "uplifting", "everything", "solutions", "gaps", "compare"] = "balanced",
    q: str = Query("", max_length=150),
    topic: str = "",
    tone: str = "",
    lean: str = "",
    source: str = "",
    ids: str = Query("", max_length=2500),
    sort: Literal["latest", "coverage", "edition"] = "edition",
    offset: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=200),
    days: int = Query(7, ge=1, le=3650),
    mute: str = Query("", max_length=300),
):
    return select(
        mode=mode, q=q, topic=topic, tone=tone, lean=lean, source=source,
        ids=ids, sort=sort, offset=offset, limit=limit, days=days, mute=mute,
    )


@app.get("/story/{sid}")
@app.get("/v1/story/{sid}")
def story(sid: str):
    found = select(ids=sid, mode="everything") if re.fullmatch(r"s_[a-f0-9]{12}", sid) else []
    if not found:
        raise HTTPException(404, "Story unavailable")
    arts = rows(
        """SELECT a.id, a.title, a.summary, a.url, a.image_url, a.source_id, a.published_at,
                  a.tone, a.tone_p, a.impact, a.lean, a.lean_p, a.clickbait,
                  a.loaded, a.loaded_terms, a.constructive, a.intensity,
                  a.polarizing, a.calm_title, o.name, o.lean_score, o.lean_n, o.side AS source_side
           FROM articles a
           JOIN sources o ON a.source_id = o.id
           WHERE story_id = ?
           ORDER BY published_at DESC""",
        (sid,),
    )
    for a in arts:
        a["url"] = _safe_url(a.get("url"))
        a["thumb_url"] = thumb_url_for(a.get("image_url"))
        a["side"] = side_of(a.pop("source_side", None))
        for k in ("tone_p", "lean_p", "loaded_terms"):
            a[k] = json.loads(a[k]) if a[k] else ([] if k == "loaded_terms" else {})
        a["tone_uncertainty"] = _entropy(a["tone_p"]) if a["tone_p"] else 1.0
        a["lean_uncertainty"] = _entropy(a["lean_p"]) if a["lean_p"] else 1.0

    synth = summarize_story(arts, lead_title=found[0]["original"])
    framing = framing_diff(arts)
    return dict(
        found[0],
        brief=synth["brief"],
        key_points=synth["key_points"],
        full_summary=synth["full_summary"],
        framing=framing,
        articles=arts,
    )


@app.get("/lookup")
def lookup(url: str = Query(max_length=2048)):
    found = rows("SELECT story_id FROM articles WHERE id = ?", (article_id(url),))
    if not found:
        raise HTTPException(404, "No matching report")
    return story(found[0]["story_id"])


@app.get("/sources")
@app.get("/v1/sources")
def sources():
    owners = _read_json(root / "posinews/publishers.json", {})
    refs = _read_json(root / "posinews/outlets_reference.json", {})
    sql = (
        "SELECT s.*, MAX(a.published_at) AS latest, AVG(a.clickbait) AS clickbait_rate "
        "FROM sources s LEFT JOIN articles a ON s.id = a.source_id WHERE s.kind != 'retired' "
        "GROUP BY s.id ORDER BY s.name"
    )
    out = []
    for r in rows(sql):
        sid = r["id"]
        pub = owners.get(sid)
        ref = refs.get(sid) or {}
        out.append({
            **r,
            "side": side_of(r["side"]),
            "measured_lean": round(float(r["lean_score"]), 4) if r["lean_score"] is not None else None,
            "lean_interval": [r["lean_lo"], r["lean_hi"]] if r["lean_lo"] is not None else None,
            "lean_rel": r["lean_rel"],
            "measured_n": int(r["lean_n"] or 0),
            "owner": pub[0] if isinstance(pub, list) and len(pub) >= 1 else None,
            "owner_url": pub[1] if isinstance(pub, list) and len(pub) >= 2 else None,
            "ref_lean": ref.get("ref_lean"),
            "ref_lean_note": ref.get("basis", ""),
            "ref_sources": ref.get("sources", []),
        })
    return out


@app.get("/stats")
@app.get("/v1/stats")
def stats():
    meta = build_meta()
    # the exported meta.json already holds the validation computed at the last export
    meta["outlet_validation"] = _read_json(root / "web/out/data/meta.json", {}).get("outlet_validation", meta["outlet_validation"])
    totals = rows(
        "SELECT COUNT(*) AS articles, COUNT(DISTINCT story_id) AS stories, "
        "(SELECT COUNT(*) FROM sources WHERE kind != 'retired') AS sources FROM articles"
    )[0]
    runs = rows("SELECT * FROM runs ORDER BY id DESC LIMIT 5")
    # single source of truth: the released metrics summary (training/finalize.py)
    summary = _read_json(root / "reports/metrics_summary.json", {})
    results = {k: {m: v.get(m) for m in ("accuracy", "macro_f1", "ece", "split")}
               for k, v in summary.get("heads", {}).items()}
    return {
        "runs": runs,
        "models": results,
        "meta": meta,
        "lean_min_n": LEAN_MIN_N,
        "story_rule": STORY_RULE,
        "threshold": STORY_SIM,
        "totals": totals,
        "topics": meta.get("topics", []),
    }


@lru_cache
def model() -> Analyzer:
    return Analyzer()


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SuitabilityRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    publisher_id: str | None = Field(default=None, max_length=64)


@app.post("/analyze")
@app.post("/v1/analyze")
def analyze(body: AnalyzeRequest, req: Request):
    _require_local_or_key(req)
    t = body.text.strip()
    if not t:
        raise HTTPException(422, "Enter a headline")
    a = model()
    res = a.analyze([t])[1][0].to_dict()
    return {
        **res,
        "tone_uncertainty": _entropy(res["tone_p"]),
        "lean_uncertainty": _entropy(res["lean_p"]),
        "calm_title": Calm(a).rewrite(t),
        "version": a.version,
    }


@app.post("/v1/suitability")
def suitability(body: SuitabilityRequest, req: Request):
    """Brand-suitability and emotional-strain scoring endpoint (Feature F4)."""
    _require_local_or_key(req)
    t = body.text.strip()
    if not t:
        raise HTTPException(422, "Enter text to score")
    a = model()
    res = a.analyze([t])[1][0].to_dict()

    # Composite brand-suitability score (0 = high risk/strain, 100 = calm/constructive)
    penalty = (
        res["loaded"] * 32.0
        + res["clickbait"] * 28.0
        + res["polarizing"] * 22.0
        + max(0.0, -res["impact"]) * 24.0
        + (res["intensity"] / 3.0) * 14.0
    )
    bonus = res["constructive"] * 12.0 + max(0.0, res["impact"]) * 8.0
    score = int(round(max(0.0, min(100.0, 92.0 - penalty + bonus))))

    flags = []
    if res["loaded"] >= 0.55:
        flags.append("loaded_language")
    if res["clickbait"] >= 0.60:
        flags.append("clickbait_framing")
    if res["polarizing"] >= 0.70:
        flags.append("polarizing_topic")
    if res["impact"] <= -0.45 and res["intensity"] >= 1.8:
        flags.append("high_distress")

    tier = "high_suitability" if score >= 75 else "standard" if score >= 50 else "caution" if score >= 30 else "avoid_sensitivity"
    return {
        "suitability_score": score,
        "tier": tier,
        "flags": flags,
        "tone": res["tone"],
        "impact": res["impact"],
        "intensity": res["intensity"],
        "constructive": res["constructive"],
        "polarizing": res["polarizing"],
        "loaded": res["loaded"],
        "loaded_terms": res["loaded_terms"],
        "clickbait": res["clickbait"],
        "topic": res["topic"],
        "calm_title": Calm(a).rewrite(t),
        "model_version": a.version,
        "disclaimer": "Automated estimate for contextual filtering; does not assess factual accuracy.",
    }


@app.get("/digest")
@app.get("/v1/digest")
def digest(mode: Literal["balanced", "uplifting", "everything", "solutions"] = "uplifting"):
    seen = set()
    out = []
    pool = select(mode=mode, limit=120)
    if mode == "uplifting":
        pool.sort(key=lambda s: s["constructive"] + s["impact"] * 0.4 - s["loaded"] * 0.3, reverse=True)
    for s in pool:
        if s["source_id"] in seen:
            continue
        seen.add(s["source_id"])
        out.append(s)
        if len(out) == 5:
            break
    return out


@app.get("/digest.txt", response_class=PlainTextResponse)
def digest_txt():
    p = assets / "data/digest.txt"
    if p.exists():
        return p.read_text()
    with closing(db.connect(readonly=True)) as con:
        return render_digest_txt(build_edition(con))


@app.get("/digest.html", response_class=HTMLResponse)
def digest_html():
    p = assets / "data/digest.html"
    if p.exists():
        return p.read_text()
    with closing(db.connect(readonly=True)) as con:
        return render_digest_html(build_edition(con))


@app.get("/digest.xml")
def digest_xml():
    p = assets / "data/digest.xml"
    data = p.read_bytes() if p.exists() else None
    if data is None:
        with closing(db.connect(readonly=True)) as con:
            data = render_digest_xml(build_edition(con))
    return Response(content=data, media_type="application/rss+xml")


@app.get("/")
def home():
    return FileResponse(assets / "index.html")


if assets.exists():
    app.mount("/assets", StaticFiles(directory=assets, check_dir=False), name="assets")
    data_dir = assets / "data"
    if data_dir.exists():
        app.mount("/data", StaticFiles(directory=data_dir, check_dir=False), name="data")
if THUMBS_DIR.exists():
    app.mount("/thumbs", StaticFiles(directory=THUMBS_DIR, check_dir=False), name="thumbs")
