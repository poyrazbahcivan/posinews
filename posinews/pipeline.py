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
from .matching import PairModel, article_keys, compatible, pair_features, terms
from .ingest import fetch_all_sync

log = logging.getLogger("posinews.pipeline")

WINDOW_H = 72          # stories are clustered inside this window
STORY_SIM = 0.57       # cosine threshold, calibrated in training/calibrate_clustering.py
STORY_RULE = "cosine"  # "pair_model" (learned), "cosine" or "cosine+anchor"
PAIR = PairModel({})   # learned same-event model, loaded from clustering.json
MAX_MEMBERS = 25       # most recent story members compared against
CALM_MIN_SCORE = 0.6   # rewrite headline when loaded or clickbait prob exceeds this
LEAN_MIN_N = 20        # articles an outlet needs before it gets a side
LEAN_WINDOW_D = 30     # rolling window for outlet lean

try:
    _cal = json.loads((db.ROOT / "models" / "heads" / "clustering.json").read_text())
    STORY_SIM = float(_cal["threshold"])
    STORY_RULE = _cal.get("rule", "cosine+anchor")
    PAIR = PairModel(_cal)
    MATCH_BACKBONE = _cal.get("backbone", "all-MiniLM-L6-v2")
except (FileNotFoundError, KeyError, ValueError):
    MATCH_BACKBONE = "all-MiniLM-L6-v2"

_match_encoder = None


def match_embed(texts: list[str], analyzer) -> np.ndarray | None:
    """Event-similarity embeddings for story clustering. The classifier encoder
    is fine-tuned for tone/topic, which pulls same-topic headlines together and
    ruins same-event matching (calibrated pair F1 0.25 vs 0.62 on the frozen
    general encoder), so clustering uses its own frozen encoder. Returns None
    when the analyzer already runs that encoder."""
    global _match_encoder
    if analyzer.encoder.cfg.name == MATCH_BACKBONE:
        return None
    if _match_encoder is None:
        from .ml.encoder import Encoder, EncoderConfig
        _match_encoder = Encoder(EncoderConfig(name=MATCH_BACKBONE, quantized=True, max_len=128))
    return _match_encoder.encode(texts, batch_size=32)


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
    Xm = match_embed(texts, analyzer)
    if Xm is not None:
        X = Xm  # stored embedding = event-similarity space (clustering, story lead)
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


def _trimmed(x: np.ndarray, q: float = 0.1) -> float:
    x = np.sort(x)
    k = int(len(x) * q)
    return float(x[k: len(x) - k].mean()) if len(x) > 2 * k else float(x.mean())


def outlet_lean(lean_ps: list[dict], rng: np.random.Generator) -> tuple[float, float, float]:
    """Trimmed mean of log P(right)/P(left) with a 95% bootstrap interval."""
    P = np.clip(np.array([[p["left"], p["right"]] for p in lean_ps], float), 1e-6, 1)
    s = np.log(P[:, 1]) - np.log(P[:, 0])
    boots = [_trimmed(rng.choice(s, len(s))) for _ in range(400)]
    return _trimmed(s), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def update_source_stats(con) -> None:
    """Outlet-level measurements. Lean is reported relative to the panel of
    general-news outlets (tertiles), and a side is only assigned when the
    outlet has enough articles and its interval clears the panel median."""
    now = now_iso()
    since = (datetime.now(timezone.utc) - timedelta(days=LEAN_WINDOW_D)).isoformat(timespec="seconds")
    con.execute("""
      UPDATE sources SET
        uplift_rate = (SELECT AVG(tone='uplifting') FROM articles a WHERE a.source_id = sources.id),
        loaded_rate = (SELECT AVG(loaded) FROM articles a WHERE a.source_id = sources.id),
        updated_at = ?""", (now,))
    rng = np.random.default_rng(0)
    stats = {}
    for src in con.execute("SELECT id, kind FROM sources").fetchall():
        ps = [json.loads(r[0]) for r in con.execute(
            "SELECT lean_p FROM articles WHERE source_id=? AND published_at>=? AND lean_p IS NOT NULL", (src["id"], since))]
        if src["kind"] != "general" or not ps:
            con.execute("UPDATE sources SET lean_score=NULL, lean_lo=NULL, lean_hi=NULL, lean_rel=NULL, lean_n=?, side=? "
                        "WHERE id=?", (len(ps), "unrated", src["id"]))
            continue
        stats[src["id"]] = (*outlet_lean(ps, rng), len(ps))
    panel = [v[0] for v in stats.values() if v[3] >= LEAN_MIN_N]
    if panel:
        q1, med, q3 = (float(np.percentile(panel, q)) for q in (100 / 3, 50, 200 / 3))
        iqr = float(np.percentile(panel, 75) - np.percentile(panel, 25)) or 1.0
        for sid, (raw, lo, hi, n) in stats.items():
            if n < LEAN_MIN_N:
                side = "unrated"
            elif raw <= q1 and hi < med:
                side = "left"
            elif raw >= q3 and lo > med:
                side = "right"
            else:
                side = "center"
            con.execute("UPDATE sources SET lean_score=?, lean_lo=?, lean_hi=?, lean_rel=?, lean_n=?, side=? WHERE id=?",
                        (round(raw, 4), round(lo, 4), round(hi, 4), round((raw - med) / iqr, 4), n, side, sid))
    con.commit()


def side_of(side: str | None) -> str:
    return side if side in ("left", "center", "right") else "unknown"


def cluster(con, new_ids: list[str]) -> int:
    """Greedy online average-linkage clustering inside the time window.

    Candidate stories are those whose mean member cosine clears a floor; a new
    article joins the candidate with the highest mean same-event probability
    (learned pair model) if it clears the calibrated threshold, else it starts
    a new story. With STORY_RULE "cosine" the mean cosine itself is thresholded."""
    since = (datetime.now(timezone.utc) - timedelta(hours=WINDOW_H)).isoformat(timespec="seconds")
    rows = con.execute(
        "SELECT id, title, summary, emb, story_id, published_at FROM articles WHERE published_at >= ? OR id IN (%s) "
        "ORDER BY published_at" % ",".join("?" * len(new_ids)), [since, *new_ids]).fetchall()
    if not rows:
        return 0
    E = np.stack([from_blob(r["emb"]) for r in rows])
    E /= np.linalg.norm(E, axis=1, keepdims=True) + 1e-9
    when = [datetime.fromisoformat(r["published_at"]) for r in rows]
    keys = [article_keys(f"{r['title']}. {r['summary'] or ''}") for r in rows]
    members: dict[str, list[int]] = {}
    for k, r in enumerate(rows):
        if r["story_id"]:
            members.setdefault(r["story_id"], []).append(k)
    new_set = set(new_ids)
    assign: dict[str, str] = {}
    touched = set()
    floor = PAIR.cos_floor if STORY_RULE == "pair_model" else STORY_SIM
    for k, r in enumerate(rows):
        if r["id"] not in new_set or r["story_id"]:
            continue
        e, stamp = E[k], when[k]
        best, best_score = None, -1.0
        live = [sid for sid, m in members.items()
                if abs(stamp - max(when[i] for i in m)) <= timedelta(hours=WINDOW_H)]
        if live:
            mean_cos = np.array([float(E[members[sid]].mean(0) @ e) for sid in live])
            for j in np.argsort(-mean_cos)[:6]:
                if mean_cos[j] < floor:
                    break
                sid = live[j]
                m = members[sid][-MAX_MEMBERS:]
                if STORY_RULE == "pair_model":
                    F = [pair_features(float(E[i] @ e), keys[i], keys[k], (stamp - when[i]).total_seconds() / 3600)
                         for i in m]
                    score = float(PAIR.proba(F).mean())
                    ok = score >= PAIR.threshold
                else:
                    score = float(mean_cos[j])
                    ok = STORY_RULE == "cosine" or compatible(terms(r["title"]), terms(rows[m[0]]["title"]), score)
                if ok and score > best_score:
                    best, best_score = sid, score
        if best is None:
            best = "s_" + uuid.uuid4().hex[:12]
        members.setdefault(best, []).append(k)
        assign[r["id"]] = best
        touched.add(best)
    for aid, sid in assign.items():
        con.execute("UPDATE articles SET story_id=? WHERE id=?", (sid, aid))
    for sid in touched:
        refresh_story(con, sid, E[members[sid]].mean(0))
    con.commit()
    return len(touched)


def refresh_story(con, sid: str, centroid: np.ndarray) -> None:
    arts = con.execute(
        """SELECT a.id, a.title, a.calm_title, a.published_at, a.emb, a.tone, a.impact, a.constructive,
                  a.polarizing, a.topic, a.source_id, s.lean_score, s.side
           FROM articles a JOIN sources s ON s.id = a.source_id WHERE a.story_id=?""", (sid,)).fetchall()
    E = np.stack([from_blob(a["emb"]) for a in arts])
    lead = arts[int((E @ centroid).argmax())]
    by_source = {}
    for a in arts:
        by_source.setdefault(a["source_id"], a["lean_score"])
    side_by = {a["source_id"]: a["side"] for a in arts}
    sides = [side_of(side_by[k]) for k in by_source]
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
