"""Independent slant measure, in the spirit of Gentzkow & Shapiro (2010):
learn how Democratic vs Republican politicians talk, then measure how close an
outlet's language is to each side.

Labels are public facts (the party of each US senator), not third-party media
bias ratings, so the measure is independent of AllSides / Ad Fontes / MBFC.
Data: 99,693 tweets by all 99 sitting senators in 2021 (m-newhauser/senator-tweets).
Evaluation is senator-held-out (GroupKFold by account): the model must
generalise to people it never saw, not memorise their style.

Article slant  = log P(R) - log P(D) of the party head on headline + lead.
Outlet slant   = trimmed mean over the outlet's articles (see outlet_lean.py).

  python -m training.slant --backbone <encoder>
"""
from __future__ import annotations

import argparse
import json
import re

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

from .heads import HEADS, REPORTS, from_sklearn, fit_temperature
from .prepare import RAW, embed

URL = re.compile(r"https?://\S+")
HANDLE = re.compile(r"[@#](\w+)")


def clean(t: str) -> str:
    t = URL.sub("", t)
    t = HANDLE.sub(lambda m: re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.group(1)), t)
    return re.sub(r"\s+", " ", t).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="all-MiniLM-L6-v2")
    a = ap.parse_args()
    d = pd.concat([pd.read_parquet(RAW / f"senator_{s}.parquet", columns=["username", "text", "party"]) for s in ("train", "test")])
    d["text"] = d.text.map(clean)
    d = d[d.text.str.len() >= 30].drop_duplicates("text").reset_index(drop=True)
    y = (d.party == "Republican").astype(int).to_numpy()  # 1 = R, 0 = D
    X = embed("senators", d.text.tolist(), a.backbone, 64)
    groups = d.username.to_numpy()
    f1s = []
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
        clf = LogisticRegression(C=1.0, max_iter=2000).fit(X[tr], y[tr])
        f1s.append(f1_score(y[te], clf.predict(X[te]), average="macro"))
    # final model on all senators; temperature on a held-out fold of senators
    tr, va = next(GroupKFold(n_splits=5).split(X, y, groups))
    clf = LogisticRegression(C=1.0, max_iter=2000).fit(X[tr], y[tr])
    head = from_sklearn("slant", ["democrat", "republican"], clf)
    fit_temperature(head, X[va], y[va])
    clf = LogisticRegression(C=1.0, max_iter=2000).fit(X, y)
    t = head.temperature
    head = from_sklearn("slant", ["democrat", "republican"], clf)
    head.temperature = t
    res = {"data": "senator tweets 2021, 99 senators", "n": int(len(d)), "backbone": a.backbone,
           "senator_held_out_macro_f1_mean": round(float(np.mean(f1s)), 4),
           "senator_held_out_macro_f1_folds": [round(float(f), 4) for f in f1s]}
    head.meta.update({"backbone": a.backbone, "max_len": 64, **res})
    head.save()
    (REPORTS / f"slant.{a.backbone}.json").write_text(json.dumps(res, indent=1))
    print(res)


if __name__ == "__main__":
    main()
