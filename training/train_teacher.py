"""Distil the teacher's labels into local heads: tone, intensity, polarizing,
constructive, topic.

Test set = the 600-item audit subset, which a second, stronger teacher (Opus)
labelled independently. We report the student against (a) the Sonnet labels it
was trained to imitate, (b) Opus, and (c) the consensus items where both
teachers agree: (c) is the cleanest estimate of real accuracy.

  python -m training.train_teacher --backbone all-MiniLM-L6-v2
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from .heads import REPORTS, metrics, train_select
from .label_teacher import TOPICS
from .prepare import ROOT, embed, teacher_table

FIELDS = {
    "tone": ["uplifting", "neutral", "distressing"],
    "intensity": ["0", "1", "2", "3"],
    "polarizing": ["0", "1"],
    "constructive": ["0", "1"],
    "topic": TOPICS,
}
MAX_LEN = 96


def encode_labels(series: pd.Series, labels: list[str]) -> np.ndarray:
    idx = {l: i for i, l in enumerate(labels)}
    return series.astype(str).map(idx).to_numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="all-MiniLM-L6-v2")
    a = ap.parse_args()
    df = teacher_table("sonnet")
    X = embed("teacher_corpus", df.text.tolist(), a.backbone, MAX_LEN)
    lab = ROOT / "data" / "labels"
    opus = pd.concat([pd.read_json(p, lines=True) for p in sorted(lab.glob("teacher_opus_*.jsonl"))]).drop_duplicates("uid").set_index("uid")
    live_uids = set(pd.read_csv(lab / "live_test_uids.csv").uid) if (lab / "live_test_uids.csv").exists() else set()
    s = df.split.to_numpy()
    tr, va, te = s == "train", s == "valid", s == "test"
    report = {"backbone": a.backbone, "n_train": int(tr.sum()), "n_valid": int(va.sum()), "n_test": int(te.sum())}
    for field, labels in FIELDS.items():
        y = encode_labels(df[field], labels)
        cw = "balanced" if field in ("tone", "polarizing", "constructive") else None
        head = train_select(field, labels, X[tr], y[tr], X[va], y[va], class_weight=cw)
        head.meta.update({"backbone": a.backbone, "max_len": MAX_LEN, "train_n": int(tr.sum()),
                          "distilled_from": "claude-sonnet teacher labels"})
        P = head.proba(X[te])
        uids = df.uid[te].to_numpy()
        y_opus = encode_labels(opus.loc[uids, field], labels)
        agree = y[te] == y_opus
        r = {
            "selected": head.meta["selected"],
            "vs_sonnet": metrics(P, y[te], labels),
            "vs_opus": metrics(P, y_opus, labels),
            "vs_consensus": metrics(P[agree], y[te][agree], labels),
            "teacher_agreement": round(float(agree.mean()), 4),
        }
        # break the consensus result down by test set: the 600-item audit
        # (2012-2026 mix) and the live temporal hold-out (newest 2026 RSS)
        is_live = np.array([u in live_uids for u in uids])
        for name, m in (("audit", ~is_live), ("live", is_live)):
            if m.any():
                mm = m & agree
                r[f"{name}_consensus"] = metrics(P[mm], y[te][mm], labels)
                r[f"{name}_vs_opus"] = metrics(P[m], y_opus[m], labels)
                r[f"{name}_teacher_agreement"] = round(float(agree[m].mean()), 4)
        head.meta["test_consensus"] = {k: r["vs_consensus"][k] for k in ("accuracy", "macro_f1", "ece")}
        head.save()
        report[field] = r
        print(f"{field:12s} {r['selected']:14s} consensus acc={r['vs_consensus']['accuracy']:.3f} "
              f"F1={r['vs_consensus']['macro_f1']:.3f} | vs opus F1={r['vs_opus']['macro_f1']:.3f} "
              f"| teachers agree {r['teacher_agreement']:.3f} | live consensus F1={r.get('live_consensus', {}).get('macro_f1', float('nan')):.3f}", flush=True)
    (REPORTS / f"eval_teacher_heads.{a.backbone}.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
