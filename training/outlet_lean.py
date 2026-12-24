"""Outlet-level lean: aggregate article scores, calibrate, attach uncertainty.

Article-level lean from a headline and lead is weak on outlets the model never
saw (Baly media split). Aggregated over many articles it becomes a usable
outlet measurement. Method:

  article score  s = log P(right) - log P(left)            (lean head, calibrated)
  outlet raw     r = 10%-trimmed mean of s
  95% interval      bootstrap over the outlet's articles (1,000 resamples)
  side              panel tertile of r, kept only when the interval clears
                    the panel median (see posinews/pipeline.py)

Evaluation: Spearman of r against outlet labels on the Baly validation and test
outlets (never trained on), and against published reference placements of our
live general-news outlets (used only to check, never to fit).

  python -m training.outlet_lean --backbone <encoder>
"""
from __future__ import annotations

import argparse
import json
import sqlite3

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .heads import REPORTS, Head
from .prepare import CACHE, ROOT, TABLES

REF_SCALE = {"left": -2, "lean-left": -1, "center": 0, "lean-right": 1, "right": 2}
MIN_N = 20


def article_scores(P: np.ndarray) -> np.ndarray:
    P = np.clip(P, 1e-6, 1)
    return np.log(P[:, 2]) - np.log(P[:, 0])


def trimmed(x: np.ndarray, q: float = 0.1) -> float:
    x = np.sort(x)
    k = int(len(x) * q)
    return float(x[k: len(x) - k].mean()) if len(x) > 2 * k else float(x.mean())


def outlet_table(scores: np.ndarray, outlets: np.ndarray, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for o in pd.unique(outlets):
        s = scores[outlets == o]
        boots = [trimmed(rng.choice(s, len(s))) for _ in range(1000)] if len(s) > 1 else [s.mean()]
        rows.append({"outlet": o, "n": len(s), "raw": trimmed(s), "lo": float(np.percentile(boots, 2.5)),
                     "hi": float(np.percentile(boots, 97.5))})
    return pd.DataFrame(rows)


def bucket3(x):
    return np.select([x <= -0.5, x >= 0.5], [-1, 1], 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="all-MiniLM-L6-v2")
    a = ap.parse_args()
    head = Head.load("lean")
    df = pd.read_parquet(TABLES / "lean.parquet")
    X = np.load(CACHE / f"lean.{a.backbone}.160.npy")
    df["s"] = article_scores(head.proba(X))
    report = {
        "method": ("outlet score = 10%-trimmed mean of log P(right) - log P(left) over the outlet's articles; "
                   "95% bootstrap interval; side = panel tertile, confirmed only when the interval clears the panel median"),
        "rejected_method": "a linear map fitted on Baly validation outlets came out unstable (negative slope on few outlets) and was dropped",
    }
    for sp in ("valid", "test"):
        g = df[df.split == sp]
        t = outlet_table(g.s.to_numpy(), g.source.to_numpy())
        t["target"] = t.outlet.map(g.groupby("source").label.mean() * 2 - 2)
        t = t[t.n >= 5]
        report[f"baly_{sp}_outlets"] = {"n_outlets": int(len(t)),
                                        "spearman": round(float(spearmanr(t.raw, t.target).statistic), 4)}
    # live outlets vs published reference placements (validation only, never used to fit anything)
    ref = json.loads((ROOT / "posinews" / "outlets_reference.json").read_text())
    dbp = ROOT / "data" / "reader.db"
    if dbp.exists():
        con = sqlite3.connect(dbp)
        kind = dict(con.execute("SELECT id, kind FROM sources").fetchall())
        side = dict(con.execute("SELECT id, side FROM sources").fetchall()) if "side" in {r[1] for r in con.execute("PRAGMA table_info(sources)")} else {}
        rows = con.execute("SELECT source_id, lean_p FROM articles WHERE lean_p IS NOT NULL").fetchall()
        rows = [r for r in rows if kind.get(r[0], "general") == "general"]
        if rows:
            P = np.array([[json.loads(r[1])[k] for k in ("left", "center", "right")] for r in rows], float)
            live = outlet_table(article_scores(P), np.array([r[0] for r in rows]))
            live["ref"] = live.outlet.map(lambda o: REF_SCALE.get(ref.get(o, {}).get("ref_lean"), np.nan))
            live["side"] = live.outlet.map(side)
            lv = live[(live.n >= MIN_N) & live.ref.notna()]
            ref3 = np.sign(lv.ref.to_numpy())
            meas = lv.side.map({"left": -1, "center": 0, "right": 1})
            called = meas.notna() & (lv.side != "center")
            report["live_outlets_vs_reference"] = {
                "n_outlets": int(len(lv)), "min_articles": MIN_N,
                "spearman": round(float(spearmanr(lv.raw, lv.ref).statistic), 4) if len(lv) > 3 else None,
                "sides_called": int(called.sum()),
                "called_side_matches_reference_direction": round(float((meas[called].to_numpy() == ref3[called.to_numpy()]).mean()), 4) if called.any() else None,
            }
            report["live_outlets"] = live.round(4).sort_values("raw").to_dict("records")
    (REPORTS / "outlet_lean.json").write_text(json.dumps(report, indent=1, default=float))
    print(json.dumps({k: v for k, v in report.items() if k != "live_outlets"}, indent=1))


def controls():
    """Ablation: does controlling for what an outlet covers improve agreement with
    published placements? Story control compares each article with other outlets'
    coverage of the same story (stories with >= 3 outlets); topic control with the
    mean of its topic. Written to reports/outlet_lean_controls.json; the release
    snapshot in outlet_lean.json is left untouched."""
    import sqlite3
    from datetime import datetime, timezone
    ref = json.loads((ROOT / "posinews" / "outlets_reference.json").read_text())
    con = sqlite3.connect(f"file:{ROOT / 'data' / 'reader.db'}?mode=ro", uri=True)
    kind = dict(con.execute("SELECT id, kind FROM sources").fetchall())
    df = pd.DataFrame(con.execute("SELECT source_id, story_id, topic, lean_p FROM articles WHERE lean_p IS NOT NULL").fetchall(),
                      columns=["o", "story", "topic", "p"])
    df = df[df.o.map(lambda o: kind.get(o) == "general")].copy()
    P = np.array([[json.loads(p)[k] for k in ("left", "center", "right")] for p in df.p], float)
    df["s"] = article_scores(P)

    def score(d, col):
        g = d.groupby("o")[col].agg([trimmed, "size"]).rename(columns={"trimmed": "raw", "size": "n"})
        g = g[g.n >= MIN_N]
        g["ref"] = g.index.map(lambda o: REF_SCALE.get(ref.get(o, {}).get("ref_lean"), np.nan))
        g = g.dropna()
        return {"n_outlets": int(len(g)), "spearman": round(float(spearmanr(g.raw, g.ref).statistic), 4)}

    many = df.groupby("story").o.transform("nunique") >= 3
    st = df[many].copy()
    st["res"] = st.s - st.groupby("story").s.transform("mean")
    df["tres"] = df.s - df.groupby("topic").s.transform("mean")
    out = {"date": datetime.now(timezone.utc).date().isoformat(), "n_articles": int(len(df)),
           "raw": score(df, "s"), "story_controlled": score(st, "res"), "topic_controlled": score(df, "tres")}
    (REPORTS / "outlet_lean_controls.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    import sys
    controls() if "--controls" in sys.argv else main()
