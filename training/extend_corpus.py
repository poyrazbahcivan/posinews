"""Grow the teacher corpus (v2): live 2026 RSS articles + more HuffPost, and
carve an in-domain *live test set* (600 newest live items) that both teachers
label. Existing uids are never renumbered, so earlier labels stay valid.

  python -m training.extend_corpus --huffpost 6500
"""
from __future__ import annotations

import argparse
import json
import sqlite3

import pandas as pd

from .label_teacher import LAB, RAW, ROOT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--huffpost", type=int, default=6500)
    ap.add_argument("--live-test", type=int, default=600)
    a = ap.parse_args()
    corpus = pd.read_parquet(LAB / "corpus.parquet")
    seen = set(corpus.title.str.lower().str.strip())
    rows = []
    # live articles: the reader database + any raw RSS snapshots
    con = sqlite3.connect(ROOT / "data" / "reader.db")
    for sid, title, summary, pub in con.execute("SELECT source_id,title,summary,published_at FROM articles"):
        rows.append({"src": "rss:" + sid, "title": title, "summary": (summary or "")[:300], "pub": pub})
    for p in sorted((ROOT / "data" / "cache").glob("rss_snapshot_*.jsonl")):
        for line in p.open():
            j = json.loads(line)
            rows.append({"src": "rss:" + j["source_id"], "title": j["title"], "summary": j["summary"][:300], "pub": j["published_at"]})
    live = pd.DataFrame(rows)
    live = live[~live.title.str.lower().str.strip().isin(seen)].drop_duplicates("title")
    live = live.sort_values("pub", ascending=False)
    # HuffPost items not used before, stratified by category
    hp = pd.read_json(RAW / "huffpost.json", lines=True)
    hp = hp[(hp.headline.str.len() > 15) & ~hp.headline.str.lower().str.strip().isin(seen)]
    per = max(1, a.huffpost // hp.category.nunique())
    hp = pd.concat(g.sample(min(per, len(g)), random_state=11) for _, g in hp.groupby("category"))
    hp = pd.DataFrame({"src": "huffpost:" + hp.category, "title": hp.headline, "summary": hp.short_description.astype(str).str[:300]})
    new = pd.concat([live.drop(columns="pub"), hp], ignore_index=True).drop_duplicates("title")
    start = int(corpus.uid.str[1:].astype(int).max()) + 1
    new["uid"] = [f"t{start + i:05d}" for i in range(len(new))]
    out = pd.concat([corpus, new[corpus.columns]], ignore_index=True)
    out.to_parquet(LAB / "corpus.parquet")
    lt = new[new.src.str.startswith("rss:")].head(a.live_test)
    lt[["uid"]].to_csv(LAB / "live_test_uids.csv", index=False)
    print(f"corpus {len(corpus)} -> {len(out)} (+{len(live)} live, +{len(hp)} huffpost); live test {len(lt)}")


if __name__ == "__main__":
    main()
