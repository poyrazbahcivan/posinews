"""Train the heads that have human-labelled public datasets:
lean (Baly et al. 2020), loaded language (BABE), clickbait (Chakraborty 2016).

  python -m training.train_supervised --backbone all-MiniLM-L6-v2
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from .heads import REPORTS, metrics, train_select
from .prepare import CACHE, TABLES

SPECS = {
    "lean": (["left", "center", "right"], 160, "balanced"),
    "loaded": (["neutral", "loaded"], 96, "balanced"),
    "clickbait": (["no", "yes"], 48, None),
}


def run(name: str, backbone: str) -> dict:
    labels, L, cw = SPECS[name]
    df = pd.read_parquet(TABLES / f"{name}.parquet")
    X = np.load(CACHE / f"{name}.{backbone}.{L}.npy")
    y = df.label.to_numpy()
    s = df.split.to_numpy()
    tr, va, te = s == "train", s == "valid", s == "test"
    t = time.time()
    head = train_select(name, labels, X[tr], y[tr], X[va], y[va], class_weight=cw)
    head.meta.update({"backbone": backbone, "max_len": L, "train_n": int(tr.sum())})
    res = {
        "head": name, "backbone": backbone, "selected": head.meta["selected"], "temperature": head.temperature,
        "grid_valid_macro_f1": head.meta["grid"], "train_seconds": round(time.time() - t, 1),
        "valid": metrics(head.proba(X[va]), y[va], labels),
        "test": metrics(head.proba(X[te]), y[te], labels),
    }
    # bag-of-words baseline on the same split, for an honest comparison
    t1 = time.time()
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=50_000, sublinear_tf=True)
    Xt = vec.fit_transform(df.text[tr])
    lr = LogisticRegression(C=4.0, max_iter=500, solver="saga", class_weight=cw).fit(Xt, y[tr])
    print(f"    [{name}] tfidf baseline {time.time()-t1:.0f}s", flush=True)
    res["tfidf_baseline_test"] = metrics(lr.predict_proba(vec.transform(df.text[te])), y[te], labels)
    head.meta["test"] = {k: res["test"][k] for k in ("accuracy", "macro_f1", "ece")}
    head.save()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="all-MiniLM-L6-v2")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    for name in SPECS:
        if a.only and name not in a.only:
            continue
        r = run(name, a.backbone)
        (REPORTS / f"eval_{name}.{a.backbone}.json").write_text(json.dumps(r, indent=1))
        print(f"{name:9s} {r['selected']:14s} test acc={r['test']['accuracy']:.3f} F1={r['test']['macro_f1']:.3f} "
              f"ECE={r['test']['ece']:.3f} | tfidf F1={r['tfidf_baseline_test']['macro_f1']:.3f} "
              f"| majority={r['test']['majority_baseline_acc']:.3f}", flush=True)


if __name__ == "__main__":
    main()
