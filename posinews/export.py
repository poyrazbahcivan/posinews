"""Export a static PosiNews edition bundle + daily digest (HTML, RSS, TXT).

Writes to web/out/data/ (configurable via --out):
  - edition.json          latest finite edition
  - editions/YYYY-MM-DD.json
  - sources.json          all 39 outlets with ownership, ref_lean, measured_lean
  - meta.json             model card summary, metrics, engine footprint
  - digest.html           daily balanced + uplifting digest (DESIGN.md tokens)
  - digest.xml            valid RSS 2.0 feed of the daily digest
  - digest.txt            plain-text digest

  python -m posinews.export
"""
from __future__ import annotations

import argparse
import html
import json
import os
from contextlib import closing
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

from . import db
from .pipeline import LEAN_MIN_N, STORY_RULE, STORY_SIM, side_of
from .summarize import framing_diff, summarize_story
from .thumbs import thumb_url_for

ROOT = db.ROOT


def _load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text())
    return default


def _safe_url(u: str | None) -> str:
    if not u:
        return "#"
    if u.startswith(("https://", "http://")):
        return u
    return "#"


def build_sources(con) -> list[dict]:
    publishers = _load_json(ROOT / "posinews/publishers.json", {})
    ref_map = _load_json(ROOT / "posinews/outlets_reference.json", {})
    rows = con.execute(
        """SELECT s.*,
                  MAX(a.published_at) AS latest,
                  AVG(a.clickbait) AS clickbait_rate
           FROM sources s
           LEFT JOIN articles a ON s.id = a.source_id
           WHERE s.kind != 'retired'
           GROUP BY s.id
           ORDER BY s.name"""
    ).fetchall()
    out = []
    for r in rows:
        sid = r["id"]
        pub = publishers.get(sid)
        owner = pub[0] if isinstance(pub, list) and len(pub) >= 1 else None
        owner_url = pub[1] if isinstance(pub, list) and len(pub) >= 2 else None
        ref = ref_map.get(sid) or {}
        out.append({
            "id": sid,
            "name": r["name"],
            "domain": r["domain"],
            "kind": r["kind"],
            "country": r["country"],
            "owner": owner,
            "owner_url": owner_url,
            "ref_lean": ref.get("ref_lean"),
            "ref_lean_note": ref.get("basis", ""),
            "ref_sources": ref.get("sources", []),
            "measured_lean": round(float(r["lean_score"]), 4) if r["lean_score"] is not None else None,
            "measured_side": side_of(r["side"]),
            "lean_interval": [r["lean_lo"], r["lean_hi"]] if r["lean_lo"] is not None else None,
            "lean_rel": r["lean_rel"],
            "measured_n": int(r["lean_n"] or 0),
            "uplift_rate": round(float(r["uplift_rate"]), 4) if r["uplift_rate"] is not None else None,
            "loaded_rate": round(float(r["loaded_rate"]), 4) if r["loaded_rate"] is not None else None,
            "clickbait_rate": round(float(r["clickbait_rate"]), 4) if r["clickbait_rate"] is not None else None,
            "latest": r["latest"],
        })
    return out


def build_edition(con, max_stories: int = 180) -> dict:
    run = con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    totals = con.execute(
        "SELECT COUNT(*) AS articles, COUNT(DISTINCT source_id) AS sources, COUNT(DISTINCT story_id) AS stories FROM articles"
    ).fetchone()
    source_rows = {
        r["id"]: dict(r)
        for r in con.execute("SELECT id, name, lean_score, lean_n, kind, side FROM sources").fetchall()
    }
    story_rows = con.execute(
        """SELECT s.*, a.title AS original, a.summary, a.calm_title, a.url,
                  a.source_id, a.loaded, a.clickbait, a.intensity
           FROM stories s
           JOIN articles a ON s.lead_article = a.id
           WHERE julianday(s.last_seen) >= (SELECT max(julianday(last_seen)) FROM stories) - 7
           ORDER BY s.n_sources DESC, s.last_seen DESC
           LIMIT ?""",
        (max_stories,),
    ).fetchall()

    stories = []
    for sr in story_rows:
        sid = sr["id"]
        arows = con.execute(
            """SELECT id, source_id, title, summary, calm_title, url, image_url, published_at,
                      tone, tone_p, impact, intensity, polarizing, constructive,
                      lean, lean_p, loaded, loaded_terms, clickbait
               FROM articles WHERE story_id = ? ORDER BY published_at DESC""",
            (sid,),
        ).fetchall()
        arts = []
        story_thumb = None
        for a in arows:
            src = source_rows.get(a["source_id"], {})
            side = side_of(src.get("side"))
            tu = thumb_url_for(a["image_url"])
            if tu and not story_thumb:
                story_thumb = tu
            arts.append({
                "id": a["id"],
                "source_id": a["source_id"],
                "name": src.get("name", a["source_id"]),
                "side": side,
                "lean_n": int(src.get("lean_n") or 0),
                "title": a["title"],
                "calm_title": a["calm_title"],
                "summary": a["summary"] or "",
                "url": _safe_url(a["url"]),
                "thumb_url": tu,
                "published_at": a["published_at"],
                "tone": a["tone"],
                "tone_p": json.loads(a["tone_p"]) if a["tone_p"] else {},
                "impact": round(float(a["impact"]), 4),
                "intensity": round(float(a["intensity"]), 3),
                "polarizing": round(float(a["polarizing"]), 4),
                "constructive": round(float(a["constructive"]), 4),
                "lean": round(float(a["lean"]), 4),
                "lean_p": json.loads(a["lean_p"]) if a["lean_p"] else {},
                "loaded": round(float(a["loaded"]), 4),
                "loaded_terms": json.loads(a["loaded_terms"]) if a["loaded_terms"] else [],
                "clickbait": round(float(a["clickbait"]), 4),
            })

        synth = summarize_story(arts, lead_title=sr["original"])
        framing = framing_diff(arts)
        stories.append({
            "id": sid,
            "title": sr["original"],
            "calm_title": sr["calm_title"],
            "summary": synth["brief"],
            "brief": synth["brief"],
            "key_points": synth["key_points"],
            "full_summary": synth["full_summary"],
            "topic": sr["topic"],
            "tone": sr["tone"],
            "impact": round(float(sr["impact"]), 4),
            "intensity": round(float(sr["intensity"]), 3),
            "constructive": round(float(sr["constructive"]), 4),
            "polarizing": round(float(sr["polarizing"]), 4),
            "loaded": round(float(sr["loaded"]), 4),
            "clickbait": round(float(sr["clickbait"]), 4),
            "first_seen": sr["first_seen"],
            "last_seen": sr["last_seen"],
            "n_sources": int(sr["n_sources"]),
            "n_articles": int(sr["n_articles"]),
            "coverage": {
                "left": int(sr["left_n"] or 0),
                "center": int(sr["center_n"] or 0),
                "right": int(sr["right_n"] or 0),
            },
            "blindspot": sr["blindspot"],
            "framing": framing,
            "publisher": source_rows.get(sr["source_id"], {}).get("name", sr["source_id"]),
            "source_id": sr["source_id"],
            "url": _safe_url(sr["url"]),
            "thumb_url": story_thumb,
            "articles": arts,
        })

    def _pick(items, n=5):
        seen, out = set(), []
        for s in items:
            if s["source_id"] in seen:
                continue
            seen.add(s["source_id"])
            out.append(s["id"])
            if len(out) >= n:
                break
        return out

    uplifting = sorted(
        [s for s in stories if s["tone"] == "uplifting" and s["loaded"] < 0.6 and s["clickbait"] < 0.7],
        key=lambda s: s["constructive"] + 0.5 * s["impact"] - 0.3 * s["loaded"],
        reverse=True,
    )
    solutions = sorted(
        [s for s in stories if s["constructive"] >= 0.5],
        key=lambda s: s["constructive"] + 0.3 * s["impact"],
        reverse=True,
    )
    essential = sorted(
        stories,
        key=lambda s: (s["n_sources"], s["last_seen"]),
        reverse=True,
    )

    now = datetime.now(timezone.utc)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "generated_at": now.isoformat(timespec="seconds"),
        "model_version": run["model_version"] if run else "unknown",
        "stats": {
            "articles": int(totals["articles"]),
            "sources": int(totals["sources"]),
            "feeds_ok": int(run["feeds_ok"] or 0) if run else 0,
            "stories": int(totals["stories"]),
        },
        "stories": stories,
        "digest": {
            "uplifting": _pick(uplifting, 5),
            "solutions": _pick(solutions, 5),
            "essential": _pick(essential, 5),
        },
    }


REF_SCALE = {"left": -2, "lean-left": -1, "center": 0, "lean-right": 1, "right": 2}


def live_validation(sources: list[dict]) -> dict:
    """Recompute the outlet-lean check on every export, so the number on the
    site always describes the sides it is showing, not the release snapshot."""
    from scipy.stats import spearmanr
    rows = [(s["measured_lean"], REF_SCALE[s["ref_lean"]], s.get("measured_side"))
            for s in sources
            if s.get("kind") == "general" and s.get("measured_lean") is not None
            and (s.get("measured_n") or 0) >= LEAN_MIN_N and s.get("ref_lean") in REF_SCALE]
    out = {"spearman": None, "n": len(rows), "min_n": LEAN_MIN_N, "sides_called": 0, "sides_match": 0, "live": True}
    if len(rows) > 3:
        out["spearman"] = round(float(spearmanr([r[0] for r in rows], [r[1] for r in rows]).statistic), 3)
    called = [(side, ref) for _, ref, side in rows if side in ("left", "right")]
    out["sides_called"] = len(called)
    out["sides_match"] = sum((side == "right") == (ref > 0) and ref != 0 for side, ref in called)
    return out


def build_meta() -> dict:
    summary = _load_json(ROOT / "reports/metrics_summary.json", {})
    engine = _load_json(ROOT / "reports/engine.json", {})
    student = _load_json(ROOT / "reports/eval_student.json", {})
    topics = _load_json(ROOT / "models/heads/topic.json", {}).get("labels", [])
    ov = _load_json(ROOT / "reports/outlet_lean.json", {}).get("live_outlets_vs_reference", {})
    return {
        "outlet_validation": {"spearman": ov.get("spearman"), "n": ov.get("n_outlets"), "min_n": LEAN_MIN_N},
        "model_version": summary.get("model_version", engine.get("version", "unknown")),
        "backbone": summary.get("backbone", "all-MiniLM-L6-v2"),
        "lean_min_n": LEAN_MIN_N,
        "story_rule": STORY_RULE,
        "story_sim": STORY_SIM,
        "topics": topics,
        "metrics": summary,
        "engine": engine,
        "student": student,
    }


def render_digest_html(edition: dict) -> str:
    by_id = {s["id"]: s for s in edition["stories"]}
    def section(title: str, ids: list[str]) -> str:
        items = []
        for sid in ids:
            s = by_id.get(sid)
            if not s:
                continue
            head = html.escape(s["calm_title"] or s["title"])
            pub = html.escape(s["publisher"])
            brief = html.escape(s["brief"][:220])
            url = html.escape(_safe_url(s["url"]))
            items.append(
                f'<li style="padding:14px 0;border-bottom:1px solid #C9D1CA;">'
                f'<a href="{url}" style="color:#141816;font-weight:700;font-size:17px;text-decoration:none;">{head}</a>'
                f'<p style="margin:6px 0 4px;color:#4A544E;font-size:14px;line-height:1.45;">{brief}</p>'
                f'<div style="color:#4A544E;font-size:13px;">{pub} | {html.escape(s["tone"].title())} | {s["n_sources"]} source(s)</div>'
                f'</li>'
            )
        return (
            f'<h2 style="margin:26px 0 8px;font-size:19px;color:#0F6A52;letter-spacing:-0.01em;">{html.escape(title)}</h2>'
            f'<ol style="list-style:none;margin:0;padding:0;">{"".join(items)}</ol>'
        )

    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<title>PosiNews Daily Digest ({edition["date"]})</title></head>'
        '<body style="margin:0;padding:32px 16px;background:#F7F8F6;color:#141816;'
        'font-family:Public Sans,system-ui,-apple-system,sans-serif;">'
        '<main style="max-width:640px;margin:0 auto;background:#FFFFFF;border:1px solid #C9D1CA;padding:28px;">'
        f'<div style="font-weight:800;font-size:24px;color:#0F6A52;letter-spacing:-0.03em;">PosiNews</div>'
        f'<div style="color:#4A544E;font-size:14px;margin-top:4px;">Daily balanced digest for {edition["date"]} | '
        f'{edition["stats"]["articles"]} articles analyzed across {edition["stats"]["sources"]} outlets locally</div>'
        + section("Uplifting progress", edition["digest"]["uplifting"])
        + section("Solutions journalism", edition["digest"]["solutions"])
        + section("Essential multi-source stories", edition["digest"]["essential"])
        + '<p style="margin:26px 0 0;color:#4A544E;font-size:12px;">'
        'You are caught up for today. All scores are computed locally with zero cloud LLM calls. '
        'Every headline links directly to its publisher.</p></main></body></html>'
    )


def render_digest_xml(edition: dict) -> bytes:
    by_id = {s["id"]: s for s in edition["stories"]}
    rss = Element("rss", {"version": "2.0"})
    ch = SubElement(rss, "channel")
    SubElement(ch, "title").text = "PosiNews Daily Balanced Digest"
    SubElement(ch, "link").text = os.environ.get("POSINEWS_BASE_URL", "https://posi.poyraz.us/")
    SubElement(ch, "description").text = "Finite daily digest scored locally for emotional impact, tone, loaded language, and perspective coverage."
    SubElement(ch, "language").text = "en-us"
    SubElement(ch, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))

    seen = set()
    for bucket, ids in (("Uplifting", edition["digest"]["uplifting"]), ("Solutions", edition["digest"]["solutions"]), ("Essential", edition["digest"]["essential"])):
        for sid in ids:
            if sid in seen:
                continue
            seen.add(sid)
            s = by_id.get(sid)
            if not s:
                continue
            it = SubElement(ch, "item")
            SubElement(it, "title").text = f"[{bucket}] {s['calm_title'] or s['title']}"
            SubElement(it, "link").text = _safe_url(s["url"])
            SubElement(it, "guid", {"isPermaLink": "false"}).text = f"posinews:{s['id']}"
            SubElement(it, "description").text = f"{s['brief']} (Source: {s['publisher']}, tone: {s['tone']}, sources: {s['n_sources']})"
            try:
                dt = datetime.fromisoformat(s["last_seen"].replace("Z", "+00:00"))
                SubElement(it, "pubDate").text = format_datetime(dt)
            except ValueError:
                pass
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + tostring(rss, encoding="utf-8")


def render_digest_txt(edition: dict) -> str:
    by_id = {s["id"]: s for s in edition["stories"]}
    lines = [f"PosiNews Daily Digest | {edition['date']}", ""]
    for label, ids in (("UPLIFTING", edition["digest"]["uplifting"]), ("SOLUTIONS", edition["digest"]["solutions"]), ("ESSENTIAL", edition["digest"]["essential"])):
        lines.append(label)
        for sid in ids:
            s = by_id.get(sid)
            if not s:
                continue
            lines.append(f"- {s['calm_title'] or s['title']}")
            lines.append(f"  {s['publisher']} | {s['tone']} | {s['n_sources']} source(s)")
            lines.append(f"  {_safe_url(s['url'])}")
        lines.append("")
    lines.append("You are caught up for today.")
    return "\n".join(lines)


def export_all(out_dir: Path | None = None, db_path: Path | None = None) -> dict:
    dest = Path(out_dir or (ROOT / "web/out/data"))
    (dest / "editions").mkdir(parents=True, exist_ok=True)
    with closing(db.connect(path=db_path, readonly=True)) as con:
        edition = build_edition(con)
        sources = build_sources(con)
    meta = build_meta()
    meta["outlet_validation"] = live_validation(sources)

    # The display has a limited HTTP buffer. Keep only the fields it scores.
    display = {"stories": [
        {"title": s["title"][:170], "publisher": s["publisher"][:60]}
        for s in edition["stories"] if s["tone"] == "uplifting" and s["loaded"] < .55
    ][:16]}
    (dest / "display.json").write_text(json.dumps(display,ensure_ascii=False))
    (dest / "edition.json").write_text(json.dumps(edition, separators=(",", ":")))
    (dest / "editions" / f"{edition['date']}.json").write_text(json.dumps(edition, separators=(",", ":")))
    (dest / "sources.json").write_text(json.dumps(sources, indent=2))
    (dest / "meta.json").write_text(json.dumps(meta, indent=2))
    (dest / "digest.html").write_text(render_digest_html(edition))
    (dest / "digest.xml").write_bytes(render_digest_xml(edition))
    (dest / "digest.txt").write_text(render_digest_txt(edition))
    return {"date": edition["date"], "stories": len(edition["stories"]), "sources": len(sources), "out_dir": str(dest)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "web/out/data"))
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    res = export_all(Path(a.out), Path(a.db) if a.db else None)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
