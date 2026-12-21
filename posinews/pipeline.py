"""One pipeline tick: fetch -> analyse -> store -> cluster into stories -> stats.

    python -m posinews.pipeline            # one tick
    python -m posinews.pipeline --loop 1800
"""
from __future__ import annotations

import argparse
import json
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np

from . import db
from .matching import terms,compatible
from .ingest import fetch_all_sync

log = logging.getLogger("posinews.pipeline")

WINDOW_H = 72          # stories are clustered inside this window
STORY_SIM = 0.62       # cosine threshold, calibrated in training/calibrate_clustering.py
LEAN_BAND = json.loads((db.ROOT / "models/heads/band.json").read_text())["band"]       # |source lean| below this = center
CALM_MIN_SCORE = 0.6   # rewrite headline when loaded or clickbait prob exceeds this

try:
    _cal = json.loads((db.ROOT / "models" / "heads" / "clustering.json").read_text())
    STORY_SIM = float(_cal["threshold"])
except (FileNotFoundError, KeyError, ValueError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_blob(v: np.ndarray) -> bytes:
    return v.astype(np.float16).tobytes()


def from_blob(b: bytes) -> np.ndarray:
    return np.frombuffer(b, dtype=np.float16).astype(np.float32)


def store_articles(con, items, analyzer, calm=None) -> list[str]:
    known = {r[0] for r in con.execute(
        f"SELECT id FROM articles WHERE id IN ({','.join('?' * len(items))})", [i.id for i in items])} if items else set()
    new = [i for i in items if i.id not in known]
    if not new:
        return []
    texts = [f"{i.title}. {i.summary}" if i.summary else i.title for i in new]
    X, res = analyzer.analyze(texts, [i.title for i in new])
    fetched = now_iso()
    for it, x, a in zip(new, X, res):
        calm_title = None
        if calm is not None:
            calm_title = calm.rewrite(it.title, it.summary)
        con.execute(
            """INSERT OR IGNORE INTO articles(id,source_id,url,title,summary,image_url,published_at,fetched_at,emb,
            tone,tone_p,impact,intensity,polarizing,constructive,topic,topic_p,lean,lean_p,loaded,loaded_terms,
            clickbait,calm_title,model_version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (it.id, it.source_id, it.url, it.title, it.summary, it.image_url, it.published_at, fetched, to_blob(x),
             a.tone, json.dumps(a.tone_p), a.impact, a.intensity, a.polarizing, a.constructive, a.topic, a.topic_p,
             a.lean, json.dumps(a.lean_p), a.loaded, json.dumps(a.loaded_terms), a.clickbait, calm_title,
             analyzer.version),
        )
    con.commit()
    return [i.id for i in new]


def update_source_stats(con) -> None:
    con.execute("""
      UPDATE sources SET
        lean_score = (SELECT AVG(lean) FROM articles a WHERE a.source_id = sources.id),
        lean_n = (SELECT COUNT(*) FROM articles a WHERE a.source_id = sources.id),
        uplift_rate = (SELECT AVG(tone='uplifting') FROM articles a WHERE a.source_id = sources.id),
        loaded_rate = (SELECT AVG(loaded) FROM articles a WHERE a.source_id = sources.id),
        updated_at = ?""", (now_iso(),))
    # Coverage is relative to the current sample of general desks.
    # Specialist desks have no political comparison group.
    vals = [r[0] for r in con.execute("SELECT lean_score FROM sources WHERE kind='general' AND lean_n>=5")]
    if vals:
        mid = float(np.median(vals))
        con.execute("UPDATE sources SET lean_score=CASE WHEN kind='general' AND lean_n>=5 THEN lean_score-? END", (mid,))
    con.commit()


def side_of(lean: float | None) -> str:
    if lean is None:
        return "unknown"
    return "left" if lean < -LEAN_BAND else "right" if lean > LEAN_BAND else "center"


def cluster(con, new_ids: list[str]) -> int:
    """Greedy online clustering against story centroids in the time window."""
    since = (datetime.now(timezone.utc) - timedelta(hours=WINDOW_H)).isoformat(timespec="seconds")
    rows = con.execute(
        "SELECT id, title, emb, story_id, published_at FROM articles WHERE published_at >= ? OR id IN (%s) ORDER BY published_at"
        % ",".join("?" * len(new_ids)), [since, *new_ids]).fetchall()
    if not rows:
        return 0
    E = np.stack([from_blob(r["emb"]) for r in rows])
    E /= np.linalg.norm(E, axis=1, keepdims=True) + 1e-9
    sums: dict[str, np.ndarray] = {}
    counts: dict[str, int] = {}
    assign: dict[str, str] = {}
    for r, e in zip(rows, E):
        if r["story_id"]:
            sid = r["story_id"]
            sums[sid] = sums.get(sid, 0) + e
            counts[sid] = counts.get(sid, 0) + 1
    new_set = set(new_ids)
    latest = {}
    anchors = {}
    for row in rows:
        if row["story_id"]:
            anchors.setdefault(row["story_id"],terms(row["title"]))
            latest[row["story_id"]] = datetime.fromisoformat(row["published_at"])
    touched = set()
    for r, e in zip(rows, E):
        if r["id"] not in new_set or r["story_id"]:
            continue
        best, best_sim = None, -1.0
        stamp = datetime.fromisoformat(r["published_at"])
        keys = [k for k in sums if abs(stamp-latest[k]) <= timedelta(hours=WINDOW_H)]
        if keys:
            C = np.stack([sums[k] / counts[k] for k in keys])
            C /= np.linalg.norm(C, axis=1, keepdims=True) + 1e-9
            sims = C @ e
            words=terms(r["title"])
            for j in np.argsort(-sims):
                if sims[j]<STORY_SIM:break
                if compatible(words,anchors[keys[j]],sims[j]):
                    best, best_sim = keys[j], float(sims[j])
                    break
        if best is None or best_sim < STORY_SIM:
            best = "s_" + uuid.uuid4().hex[:12]
            anchors[best]=terms(r["title"])
            sums[best] = np.zeros_like(e)
            counts[best] = 0
        sums[best] = sums[best] + e
        counts[best] += 1
        latest[best] = max(stamp, latest.get(best,stamp))
        assign[r["id"]] = best
        touched.add(best)
    for aid, sid in assign.items():
        con.execute("UPDATE articles SET story_id=? WHERE id=?", (sid, aid))
    for sid in sums:
        refresh_story(con, sid, sums[sid] / counts[sid])
    con.commit()
    return len(touched)


def refresh_story(con, sid: str, centroid: np.ndarray) -> None:
    arts = con.execute(
        """SELECT a.id, a.title, a.calm_title, a.published_at, a.emb, a.tone, a.impact, a.constructive,
                  a.polarizing, a.topic, a.source_id, s.lean_score
           FROM articles a JOIN sources s ON s.id = a.source_id WHERE a.story_id=?""", (sid,)).fetchall()
    E = np.stack([from_blob(a["emb"]) for a in arts])
    lead = arts[int((E @ centroid).argmax())]
    by_source = {}
    for a in arts:
        by_source.setdefault(a["source_id"], a["lean_score"])
    sides = [side_of(v) for v in by_source.values()]
    L, Cn, R = sides.count("left"), sides.count("center"), sides.count("right")
    blindspot = None
    if L + Cn + R >= 4:
        if L + R >= 3 and R == 0 and L / (L + Cn + R) >= 0.5:
            blindspot = "right"   # the right is not covering it
        elif L + R >= 3 and L == 0 and R / (L + Cn + R) >= 0.5:
            blindspot = "left"
    impact = float(np.mean([a["impact"] for a in arts]))
    tone = "uplifting" if impact > 0.25 else "distressing" if impact < -0.25 else "neutral"
    topics = [a["topic"] for a in arts]
    leans = [v for v in by_source.values() if v is not None]
    con.execute(
        """INSERT INTO stories(id,title,lead_article,first_seen,last_seen,n_articles,n_sources,left_n,center_n,right_n,
           blindspot,tone,impact,constructive,polarizing,topic,coverage_gap)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET title=excluded.title, lead_article=excluded.lead_article,
           first_seen=excluded.first_seen, last_seen=excluded.last_seen, n_articles=excluded.n_articles,
           n_sources=excluded.n_sources, left_n=excluded.left_n, center_n=excluded.center_n, right_n=excluded.right_n,
           blindspot=excluded.blindspot, tone=excluded.tone, impact=excluded.impact,
           constructive=excluded.constructive, polarizing=excluded.polarizing, topic=excluded.topic,
           coverage_gap=excluded.coverage_gap""",
        (sid, lead["calm_title"] or lead["title"], lead["id"], min(a["published_at"] for a in arts),
         max(a["published_at"] for a in arts), len(arts), len(by_source), L, Cn, R, blindspot, tone, round(impact, 4),
         round(float(np.mean([a["constructive"] for a in arts])), 4),
         round(float(np.mean([a["polarizing"] for a in arts])), 4), max(sorted(set(topics)), key=topics.count),
         round(float(max(leans) - min(leans)), 4) if len(leans) > 1 else 0.0),
    )


def tick(con=None, analyzer=None, calm=None) -> dict:
    from .ml.analyze import Analyzer

    con = con or db.connect()
    db.sync_sources(con)
    analyzer = analyzer or Analyzer()
    started = now_iso()
    t0 = time.perf_counter()
    items, stats = fetch_all_sync(con)
    t1 = time.perf_counter()
    new_ids = store_articles(con, items, analyzer, calm)
    t2 = time.perf_counter()
    update_source_stats(con)
    pending = [r[0] for r in con.execute("SELECT id FROM articles WHERE story_id IS NULL")]
    n_stories = cluster(con, pending) if pending else 0
    t3 = time.perf_counter()
    rec = {"started_at": started, "finished_at": now_iso(), "feeds_ok": stats["ok"], "feeds_failed": stats["failed"],
           "feeds_not_modified": stats["not_modified"], "new_articles": len(new_ids), "stories_touched": n_stories,
           "fetch_ms": int((t1 - t0) * 1000), "classify_ms": int((t2 - t1) * 1000), "cluster_ms": int((t3 - t2) * 1000),
           "model_version": analyzer.version}
    con.execute(f"INSERT INTO runs({','.join(rec)}) VALUES({','.join('?' * len(rec))})", list(rec.values()))
    con.commit()
    log.info("tick %s", rec)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, default=0, help="seconds between ticks; 0 = run once")
    ap.add_argument("--calm", action="store_true", help="enable local headline rewriting")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from .ml.analyze import Analyzer

    con = db.connect()
    analyzer = Analyzer()
    calm = None
    if a.calm:
        from .ml.calm import Calm

        calm = Calm(analyzer)
    while True:
        try:
            tick(con, analyzer, calm)
        except Exception:  # keep the loop alive; the run table shows gaps
            if not a.loop: raise
            log.exception("tick failed")
        if not a.loop:
            break
        time.sleep(a.loop)


if __name__ == "__main__":
    main()
