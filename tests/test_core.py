"""Unit tests for the measurement logic: outlet lean, panel sides, migrations,
story clustering rule and the int8 encoder loader."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from posinews import db
from posinews.pipeline import LEAN_MIN_N, outlet_lean, side_of, update_source_stats
from training.calibrate_clustering import decide
from training.outlet_lean import article_scores, outlet_table, trimmed


def _p(left, right):
    return {"left": left, "center": 1 - left - right, "right": right}


def test_outlet_lean_direction_and_interval():
    rng = np.random.default_rng(0)
    left = outlet_lean([_p(0.6, 0.2)] * 30, rng)
    right = outlet_lean([_p(0.2, 0.6)] * 30, rng)
    assert left[0] < 0 < right[0]
    for raw, lo, hi in (left, right):
        assert lo <= raw <= hi


def test_trimmed_mean_resists_outliers():
    x = np.r_[np.zeros(18), 100.0, -100.0]
    assert trimmed(x) == 0.0


def test_article_scores_log_ratio():
    s = article_scores(np.array([[0.5, 0.0, 0.5], [0.25, 0.25, 0.5]]))
    assert s[0] == pytest.approx(0.0)
    assert s[1] == pytest.approx(np.log(2))


def test_outlet_table_bootstrap_bounds():
    rng = np.random.default_rng(1)
    s = rng.normal(0.3, 1.0, 200)
    t = outlet_table(s, np.array(["a"] * 200))
    row = t.iloc[0]
    assert row.n == 200 and row.lo < row.raw < row.hi
    assert row.hi - row.lo < 0.5


def test_side_of_maps_unknowns():
    assert side_of("left") == "left"
    assert side_of("unrated") == "unknown"
    assert side_of(None) == "unknown"


def test_migration_adds_columns_to_old_db(tmp_path):
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE sources (id TEXT PRIMARY KEY, name TEXT NOT NULL, domain TEXT NOT NULL, "
                "kind TEXT NOT NULL, country TEXT NOT NULL, lean_score REAL, lean_n INTEGER DEFAULT 0, "
                "uplift_rate REAL, loaded_rate REAL, updated_at TEXT)")
    con.commit()
    con.close()
    con = db.connect(p)
    cols = {r[1] for r in con.execute("PRAGMA table_info(sources)")}
    assert {"side", "lean_lo", "lean_hi", "lean_rel"} <= cols
    db.connect(p)  # idempotent


def test_panel_sides(tmp_path):
    con = db.connect(tmp_path / "t.db")
    now = datetime.now(timezone.utc)
    specs = {"l": (0.7, 0.1), "c1": (0.4, 0.4), "c2": (0.41, 0.39), "c3": (0.39, 0.41), "r": (0.1, 0.7)}
    for sid in [*specs, "thin", "sci"]:
        con.execute("INSERT INTO sources(id,name,domain,kind,country) VALUES(?,?,?,?,?)",
                    (sid, sid, sid + ".test", "science" if sid == "sci" else "general", "US"))
    rng = np.random.default_rng(0)
    k = 0

    def add(sid, left, right):
        nonlocal k
        k += 1
        jitter = rng.uniform(-0.03, 0.03)
        con.execute("INSERT INTO articles(id,source_id,url,title,published_at,fetched_at,tone,loaded,lean_p) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (f"a{k}", sid, f"https://{sid}.test/{k}", "t", (now - timedelta(hours=k % 48)).isoformat(),
                     now.isoformat(), "neutral", 0.1, json.dumps(_p(left + jitter, right - jitter))))

    for sid, (l, r) in specs.items():
        for _ in range(LEAN_MIN_N + 5):
            add(sid, l, r)
    for _ in range(5):
        add("thin", 0.8, 0.1)
    for _ in range(30):
        add("sci", 0.1, 0.8)
    con.commit()
    update_source_stats(con)
    side = dict(con.execute("SELECT id, side FROM sources").fetchall())
    assert side["l"] == "left" and side["r"] == "right"
    assert side["c1"] == "center"
    assert side["thin"] == "unrated", "too few articles must not get a side"
    assert side["sci"] == "unrated", "non-general desks are not placed politically"
    lean = dict(con.execute("SELECT id, lean_score FROM sources").fetchall())
    assert lean["sci"] is None and lean["l"] < lean["c1"] < lean["r"]


def test_clustering_rules():
    cos = np.array([0.9, 0.7, 0.7, 0.5])
    anchor = np.array([False, True, False, True])
    assert decide(cos, anchor, "cosine", 0.6).tolist() == [True, True, True, False]
    # with anchors required, mid-similarity pairs need a shared named entity; very high cosine passes anyway
    assert decide(cos, anchor, "cosine+anchor", 0.6).tolist() == [True, True, False, False]


def test_pair_model_separates_event_from_topic():
    import json as _json
    from posinews.matching import PairModel, article_keys, pair_features
    from posinews.db import ROOT
    pm = PairModel(_json.loads((ROOT / "models/heads/clustering.json").read_text()))
    a = article_keys("Frankie Valli, Four Seasons frontman, dies at 92")
    b = article_keys("Frankie Valli, lead singer of The Four Seasons, dead at 92")
    c = article_keys("Senate passes college sports overhaul, sending bill to Trump")
    same = pm.proba([pair_features(0.80, a, b, 3)])[0]
    diff = pm.proba([pair_features(0.45, a, c, 3)])[0]
    assert same >= pm.threshold > diff


def test_summary_skips_digests_and_off_topic_sentences():
    from posinews.summarize import summarize_story
    arts = [
        {"title": "Morning news brief", "summary": "In today's issue: Trump meets Eisenkot. Boebert heads to Cameo. Programming note: we're off Monday.", "name": "NPR"},
        {"title": "Trump meets Eisenkot at Mar-a-Lago", "summary": "Trump met Israeli Prime Minister Gadi Eisenkot at Mar-a-Lago on Tuesday to discuss Iran.", "name": "CNBC"},
        {"title": "Eisenkot and Trump discuss Iran strikes", "summary": "Eisenkot told Trump that Israel wants a new approach on Iran after their first meeting.", "name": "BBC"},
    ]
    r = summarize_story(arts, arts[1]["title"])
    text = r["full_summary"]
    assert "Eisenkot" in r["brief"]
    assert "Programming note" not in text and "Cameo" not in text


def test_live_validation_counts_sides():
    from posinews.export import live_validation
    src = [{"kind": "general", "measured_lean": v, "measured_n": 50, "ref_lean": ref, "measured_side": side}
           for v, ref, side in [(-2, "left", "left"), (-1, "lean-left", "center"), (0, "center", "center"),
                                (1, "lean-right", "center"), (2, "right", "right"), (1.5, "left", "right")]]
    src.append({"kind": "science", "measured_lean": 0, "measured_n": 50, "ref_lean": "center", "measured_side": "unrated"})
    v = live_validation(src)
    assert v["n"] == 6 and v["sides_called"] == 3 and v["sides_match"] == 2
    assert 0 < v["spearman"] < 1
