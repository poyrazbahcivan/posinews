"""Single source of truth for released metrics: reports/metrics_summary.json and
models/MANIFEST.json (SHA-256 of every model file the runtimes load).

Reads the evaluation reports written by the training scripts; it does not
retrain anything. Also re-measures fp32-vs-int8 parity and CPU latency for the
selected encoder.

  python -m training.finalize
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from posinews.ml.analyze import HEAD_NAMES, Analyzer
from posinews.ml.encoder import Encoder, EncoderConfig
from training.prepare import ROOT, teacher_table

REPORTS = ROOT / "reports"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encoder_dir(backbone: str) -> Path:
    ours = ROOT / "models" / "encoders" / backbone
    return ours if (ours / "encoder.json").exists() else ROOT / "models" / "backbones" / backbone


def load(name: str, default=None):
    p = REPORTS / name
    return json.loads(p.read_text()) if p.exists() else default


def parity_and_latency(df_test: pd.DataFrame, backbone: str) -> tuple[dict, dict]:
    texts, titles = df_test.text.tolist(), df_test.title.tolist()
    enc_q = Encoder(EncoderConfig(name=backbone, quantized=True, max_len=96, threads=4))
    enc_f = Encoder(EncoderConfig(name=backbone, quantized=False, max_len=96, threads=4))
    az_q, az_f = Analyzer(encoder=enc_q), Analyzer(encoder=enc_f)
    t0 = time.perf_counter()
    Xq = enc_q.encode(texts, batch_size=32)
    tq = time.perf_counter() - t0
    t0 = time.perf_counter()
    Xf = enc_f.encode(texts, batch_size=32)
    tf = time.perf_counter() - t0
    d = encoder_dir(backbone)
    parity = {
        "n_items": len(texts),
        "embedding_cosine_mean": round(float((Xq * Xf).sum(1).mean()), 5),
        "speedup": round(tf / max(tq, 1e-6), 2),
        "fp32_bytes": (d / "model.onnx").stat().st_size,
        "int8_bytes": (d / "model_quantized.onnx").stat().st_size,
        "heads": {n: {"label_agreement": round(float((az_q.heads[n].proba(Xq).argmax(1) == az_f.heads[n].proba(Xf).argmax(1)).mean()), 4)}
                  for n in HEAD_NAMES},
    }
    parity["min_label_agreement"] = min(v["label_agreement"] for v in parity["heads"].values())
    az_q.analyze(texts[:5], titles[:5])
    b1 = []
    for t, ti in zip(texts[:60], titles[:60]):
        s = time.perf_counter_ns()
        az_q.analyze([t], [ti])
        b1.append((time.perf_counter_ns() - s) / 1e6)
    b32 = []
    for i in range(0, 96, 32):
        s = time.perf_counter_ns()
        az_q.analyze(texts[i:i + 32], titles[i:i + 32])
        b32.append((time.perf_counter_ns() - s) / 1e6 / 32)
    latency = {"device": "CPU (i7-8700, 4 ONNX Runtime threads, int8)",
               "batch_1": {"median_ms": round(float(np.median(b1)), 2), "p95_ms": round(float(np.percentile(b1, 95)), 2)},
               "batch_32": {"median_ms_per_headline": round(float(np.median(b32)), 2),
                            "throughput_headlines_per_sec": round(float(1000 / np.median(b32)), 1)}}
    return parity, latency


def main() -> None:
    az = Analyzer()
    backbone = az.encoder.cfg.name
    df = teacher_table("sonnet")
    df_test = df[df.split == "test"]
    parity, latency = parity_and_latency(df_test, backbone)
    teacher = load(f"eval_teacher_heads.{backbone}.json", {})
    heads = {}
    for f in ("tone", "intensity", "polarizing", "constructive", "topic"):
        r = teacher[f]
        heads[f] = {
            "selected": r["selected"], "split": "Held-out teacher test (audit 600 + live 2026 hold-out 399), consensus items",
            "accuracy": r["vs_consensus"]["accuracy"], "macro_f1": r["vs_consensus"]["macro_f1"], "ece": r["vs_consensus"]["ece"],
            "vs_opus_macro_f1": r["vs_opus"]["macro_f1"],
            "live_consensus_macro_f1": r.get("live_consensus", {}).get("macro_f1"),
            "audit_consensus_macro_f1": r.get("audit_consensus", {}).get("macro_f1"),
            "teacher_agreement": r["teacher_agreement"], "majority_baseline_acc": r["vs_consensus"]["majority_baseline_acc"],
            "per_class_f1": r["vs_consensus"]["per_class_f1"],
        }
    split_names = {"loaded": "BABE official test split", "clickbait": "Chakraborty held-out test split",
                   "lean": "Baly media split (unseen outlets)"}
    for f in ("loaded", "clickbait", "lean"):
        r = load(f"eval_{f}.{backbone}.json")
        heads[f] = {"selected": r["selected"], "split": f"{split_names[f]} (n={r['test']['n']})",
                    "accuracy": r["test"]["accuracy"], "macro_f1": r["test"]["macro_f1"], "ece": r["test"]["ece"],
                    "tfidf_baseline_macro_f1": r["tfidf_baseline_test"]["macro_f1"],
                    "majority_baseline_acc": r["test"]["majority_baseline_acc"]}
    enc_meta = json.loads((encoder_dir(backbone) / "encoder.json").read_text()) if (encoder_dir(backbone) / "encoder.json").exists() else {}
    outlet = load("outlet_lean.json", {})
    summary = {
        "model_version": az.version,
        "backbone": backbone,
        "encoder": {k: enc_meta.get(k) for k in ("base_model", "pooling", "epochs", "best_score", "train_seconds", "task_sizes")},
        "teacher_corpus": {"n_labelled": int(len(df)), "n_train": int((df.split == "train").sum()),
                           "n_valid": int((df.split == "valid").sum()), "n_test": int((df.split == "test").sum())},
        "teacher_agreement_audit": load("teacher_agreement.json"),
        "teacher_agreement_live": load("teacher_agreement_live.json"),
        "heads": heads,
        "ablation": load("ablation_v3.json"),
        "clustering": load("clustering.json"),
        "outlet_lean": {k: v for k, v in outlet.items() if k != "live_outlets"},
        "slant_negative_result": load("slant.all-MiniLM-L6-v2.json"),
        "fp32_vs_int8_parity": parity,
        "latency": latency,
    }
    (REPORTS / "metrics_summary.json").write_text(json.dumps(summary, indent=1))
    d = encoder_dir(backbone)
    rels = [str((d / n).relative_to(ROOT)) for n in ("model_quantized.onnx", "tokenizer.json")]
    rels += [f"models/heads/{n}.json" for n in HEAD_NAMES]
    rels += [r for r in ("models/heads/loaded_lexicon.json", "models/heads/clustering.json") if (ROOT / r).exists()]
    manifest = {
        "model_version": az.version, "backbone": backbone,
        "encoder_file": rels[0], "tokenizer_file": rels[1], "pooling": az.encoder.pooling, "dim": 384, "max_len": 128,
        "heads": list(HEAD_NAMES),
        "files": {r: {"bytes": (ROOT / r).stat().st_size, "sha256": sha256_file(ROOT / r)} for r in rels},
        "metrics_summary_path": "reports/metrics_summary.json",
        "headline_metrics": {k: {"test_macro_f1": v["macro_f1"], "test_accuracy": v["accuracy"], "ece": v["ece"]} for k, v in heads.items()},
    }
    (ROOT / "models" / "MANIFEST.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: (v["macro_f1"], v.get("live_consensus_macro_f1")) for k, v in heads.items()}, indent=1))
    print("parity", parity["embedding_cosine_mean"], parity["min_label_agreement"], "latency", latency["batch_1"])


if __name__ == "__main__":
    main()
