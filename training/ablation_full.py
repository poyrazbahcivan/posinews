"""Full honest evaluation, baseline comparison, fp32-vs-int8 parity, latency benchmark,
and single-source-of-truth manifest/metrics export.

  OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.ablation_full
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import FeatureUnion

from posinews.ml.analyze import HEAD_NAMES, Analyzer
from posinews.ml.encoder import Encoder, EncoderConfig
from training.heads import HEADS, REPORTS, Head, metrics
from training.prepare import CACHE, ROOT, TABLES, teacher_table
from training.train_teacher import FIELDS, encode_labels


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_tfidf_union() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=40000, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=5, max_features=40000, sublinear_tf=True)),
    ])


def tfidf_teacher_baselines(df: pd.DataFrame, opus: pd.DataFrame) -> dict:
    tr = df.split.to_numpy() == "train"
    te = df.split.to_numpy() == "test"
    uids = df.uid[te].to_numpy()
    vec = make_tfidf_union()
    Xtr = vec.fit_transform(df.text.to_numpy()[tr])
    Xte = vec.transform(df.text.to_numpy()[te])
    out = {}
    for field, labels in FIELDS.items():
        y = encode_labels(df[field], labels)
        y_opus = encode_labels(opus.loc[uids, field], labels)
        cw = "balanced" if field in ("tone", "polarizing", "constructive") else None
        clf = LogisticRegression(C=2.0, max_iter=500, class_weight=cw, solver="saga", random_state=42)
        clf.fit(Xtr, y[tr])
        p = clf.predict_proba(Xte)
        agree = y[te] == y_opus
        out[field] = {
            "vs_sonnet": metrics(p, y[te], labels),
            "vs_opus": metrics(p, y_opus, labels),
            "vs_consensus": metrics(p[agree], y[te][agree], labels),
        }
        print(f"  tfidf teacher [{field:12s}] vs_opus F1={out[field]['vs_opus']['macro_f1']:.4f}", flush=True)
    return out


def outlet_lean_eval() -> dict:
    df = pd.read_parquet(TABLES / "lean.parquet")
    h = Head.load("lean")
    X = np.load(CACHE / f"lean.{h.meta['backbone']}.160.npy")
    p_dense = h.proba(X)

    # Evaluate calibrated dense + TF-IDF blend using validation outlets only
    tr = df.split.to_numpy() == "train"
    va = df.split.to_numpy() == "valid"
    te = df.split.to_numpy() == "test"
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=50000, sublinear_tf=True)
    Xtr = vec.fit_transform(df.text.to_numpy()[tr])
    clf = LogisticRegression(C=4.0, class_weight="balanced", solver="saga", random_state=42, max_iter=500).fit(Xtr, df.label.to_numpy()[tr])
    p_lex = clf.predict_proba(vec.transform(df.text.to_numpy()))

    best_w, best_f1 = 0.0, -1.0
    for w in np.linspace(0.0, 1.0, 11):
        pm = (1 - w) * p_dense[va] + w * p_lex[va]
        f1 = f1_score(df.label.to_numpy()[va], pm.argmax(1), average="macro")
        if f1 > best_f1:
            best_f1, best_w = float(f1), round(float(w), 2)

    p_hyb = (1 - best_w) * p_dense + best_w * p_lex
    res = {
        "dense_test": metrics(p_dense[te], df.label.to_numpy()[te], h.labels),
        "tfidf_test": metrics(p_lex[te], df.label.to_numpy()[te], h.labels),
        "hybrid_weight_tfidf": best_w,
        "hybrid_valid": metrics(p_hyb[va], df.label.to_numpy()[va], h.labels),
        "hybrid_test": metrics(p_hyb[te], df.label.to_numpy()[te], h.labels),
        "outlet_level": {},
    }
    band = json.loads((HEADS / "band.json").read_text())["band"]
    for name, probs in (("dense", p_dense), ("hybrid", p_hyb)):
        tmp = df.copy()
        tmp["score"] = probs[:, 2] - probs[:, 0]
        g_te = tmp[tmp.split == "test"].groupby("source").agg(score=("score", "mean"), target=("label", "mean"), n=("label", "size"))
        pred_all = np.select([g_te.score < -band, g_te.score > band], [0, 2], 1)
        g5 = g_te[g_te.n >= 5]
        pred5 = np.select([g5.score < -band, g5.score > band], [0, 2], 1)
        res["outlet_level"][name] = {
            "all_test_outlets": {
                "n_outlets": int(len(g_te)),
                "spearman": round(float(spearmanr(g_te.score, g_te.target).statistic), 4),
                "macro_f1": round(float(f1_score(g_te.target.round(), pred_all, average="macro", labels=[0, 1, 2], zero_division=0)), 4),
                "band": band,
            },
            "outlets_min_5_articles": {
                "n_outlets": int(len(g5)),
                "spearman": round(float(spearmanr(g5.score, g5.target).statistic), 4),
                "macro_f1": round(float(f1_score(g5.target.round(), pred5, average="macro", labels=[0, 1, 2], zero_division=0)), 4),
                "band": band,
            },
        }
    return res


def fp32_vs_int8_parity(df_test: pd.DataFrame, backbone: str) -> dict:
    texts = df_test.text.tolist()
    titles = df_test.title.tolist()
    enc_q = Encoder(EncoderConfig(name=backbone, quantized=True, max_len=96, threads=4))
    enc_f = Encoder(EncoderConfig(name=backbone, quantized=False, max_len=96, threads=4))
    az_q = Analyzer(encoder=enc_q)
    az_f = Analyzer(encoder=enc_f)

    t0 = time.perf_counter()
    Xq = enc_q.encode(texts, batch_size=32)
    t_q = time.perf_counter() - t0
    t0 = time.perf_counter()
    Xf = enc_f.encode(texts, batch_size=32)
    t_f = time.perf_counter() - t0

    cos = np.sum(Xq * Xf, axis=1)
    agreement = {}
    for name in HEAD_NAMES:
        pq = az_q.heads[name].proba(Xq)
        pf = az_f.heads[name].proba(Xf)
        agreement[name] = {
            "label_agreement": round(float((pq.argmax(1) == pf.argmax(1)).mean()), 4),
            "mean_abs_prob_diff": round(float(np.abs(pq - pf).mean()), 5),
            "max_abs_prob_diff": round(float(np.abs(pq - pf).max()), 5),
        }
    return {
        "backbone": backbone,
        "n_items": len(texts),
        "embedding_cosine_mean": round(float(cos.mean()), 5),
        "embedding_cosine_min": round(float(cos.min()), 5),
        "fp32_encode_seconds": round(t_f, 3),
        "int8_encode_seconds": round(t_q, 3),
        "speedup_int8_vs_fp32": round(t_f / max(t_q, 1e-6), 2),
        "fp32_size_bytes": int((ROOT / "models/backbones" / backbone / "model.onnx").stat().st_size),
        "int8_size_bytes": int((ROOT / "models/backbones" / backbone / "model_quantized.onnx").stat().st_size),
        "heads": agreement,
    }


def latency_benchmark(df_test: pd.DataFrame, backbone: str) -> dict:
    enc = Encoder(EncoderConfig(name=backbone, quantized=True, max_len=96, threads=4))
    az = Analyzer(encoder=enc)
    sample = df_test.text.tolist()[:120]
    titles = df_test.title.tolist()[:120]
    # Warmup
    az.analyze(sample[:5], titles[:5])

    b1_ms = []
    for txt, ttl in zip(sample[:60], titles[:60]):
        t0 = time.perf_counter_ns()
        az.analyze([txt], [ttl])
        b1_ms.append((time.perf_counter_ns() - t0) / 1e6)

    b32_ms_per_item = []
    for i in range(0, 96, 32):
        t0 = time.perf_counter_ns()
        az.analyze(sample[i:i+32], titles[i:i+32])
        b32_ms_per_item.append(((time.perf_counter_ns() - t0) / 1e6) / 32.0)

    return {
        "device": "CPU (i7-8700, 4 ORT threads, int8 ONNX)",
        "batch_1": {
            "n_runs": len(b1_ms),
            "median_ms": round(float(np.median(b1_ms)), 2),
            "p95_ms": round(float(np.percentile(b1_ms, 95)), 2),
        },
        "batch_32": {
            "n_batches": len(b32_ms_per_item),
            "median_ms_per_headline": round(float(np.median(b32_ms_per_item)), 2),
            "throughput_headlines_per_sec": round(float(1000.0 / np.median(b32_ms_per_item)), 1),
        },
    }


def build_manifest(az: Analyzer, backbone: str, summary: dict) -> dict:
    bdir = ROOT / "models/backbones" / backbone
    files = {}
    for rel in (
        f"models/backbones/{backbone}/model_quantized.onnx",
        f"models/backbones/{backbone}/tokenizer.json",
        f"models/backbones/{backbone}/config.json",
    ):
        p = ROOT / rel
        files[rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for name in HEAD_NAMES:
        rel = f"models/heads/{name}.json"
        p = ROOT / rel
        files[rel] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    for extra in ("models/heads/loaded_lexicon.json", "models/heads/band.json", "models/heads/clustering.json"):
        p = ROOT / extra
        if p.exists():
            files[extra] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    manifest = {
        "model_version": az.version,
        "backbone": backbone,
        "encoder_file": f"models/backbones/{backbone}/model_quantized.onnx",
        "tokenizer_file": f"models/backbones/{backbone}/tokenizer.json",
        "pooling": "mean" if "MiniLM" in backbone else "cls",
        "dim": 384,
        "max_len": 128,
        "heads": list(HEAD_NAMES),
        "files": files,
        "metrics_summary_path": "reports/metrics_summary.json",
        "headline_metrics": {k: {"test_macro_f1": v["macro_f1"], "test_accuracy": v["accuracy"], "ece": v["ece"]}
                             for k, v in summary["heads"].items()},
    }
    (ROOT / "models/MANIFEST.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main() -> None:
    print("Loading teacher table & Opus audit...", flush=True)
    df = teacher_table("sonnet")
    opus = pd.read_json(ROOT / "data/labels/teacher_opus_audit.jsonl", lines=True).set_index("uid")
    df_test = df[df.split == "test"].copy()
    az = Analyzer()
    backbone = az.encoder.cfg.name

    print("1/4 TF-IDF baselines for teacher heads...", flush=True)
    tfidf_t = tfidf_teacher_baselines(df, opus)

    print("2/4 Lean outlet-level & hybrid evaluation...", flush=True)
    lean_eval = outlet_lean_eval()

    print("3/4 fp32 vs int8 ONNX parity on 600 audit items...", flush=True)
    parity = fp32_vs_int8_parity(df_test, backbone)

    print("4/4 CPU latency benchmark...", flush=True)
    latency = latency_benchmark(df_test, backbone)

    eval_teacher = json.loads((REPORTS / f"eval_teacher_heads.{backbone}.json").read_text())
    eval_loaded = json.loads((REPORTS / f"eval_loaded.{backbone}.json").read_text())
    eval_clickbait = json.loads((REPORTS / f"eval_clickbait.{backbone}.json").read_text())
    eval_lean = json.loads((REPORTS / f"eval_lean.{backbone}.json").read_text())
    teacher_agree = json.loads((REPORTS / "teacher_agreement.json").read_text())
    ablation_prev = json.loads((REPORTS / "ablation.json").read_text())
    clustering = json.loads((HEADS / "clustering.json").read_text())

    # Update ablation.json with full baseline + size + latency context
    ablation_full = {
        "selected_backbone": backbone,
        "selection_rationale": (
            "all-MiniLM-L6-v2 (22.97 MB int8) is kept as the runtime default because it is "
            "32% smaller in the browser download than bge-small-en-v1.5 (34.01 MB) and within "
            "0.017 mean macro-F1 on the teacher validation probe."
        ),
        "backbone_probe_validation_macro_f1": ablation_prev,
        "fp32_vs_int8_parity": parity,
        "latency": latency,
        "lean_outlet_and_hybrid": lean_eval,
    }
    (REPORTS / "ablation_full.json").write_text(json.dumps(ablation_full, indent=2))

    heads_summary = {}
    for field in FIELDS:
        ev = eval_teacher[field]
        vs_o = ev["vs_opus"]
        vs_c = ev["vs_consensus"]
        heads_summary[field] = {
            "selected": ev["selected"],
            "split": "600-item Opus audit (held out)",
            "accuracy": vs_o["accuracy"],
            "macro_f1": vs_o["macro_f1"],
            "ece": vs_o["ece"],
            "consensus_accuracy": vs_c["accuracy"],
            "consensus_macro_f1": vs_c["macro_f1"],
            "majority_baseline_acc": vs_o["majority_baseline_acc"],
            "tfidf_baseline_macro_f1": tfidf_t[field]["vs_opus"]["macro_f1"],
            "per_class_f1": vs_o["per_class_f1"],
            "teacher_agreement": ev["teacher_agreement"],
        }
    for name, ev, split_label in (
        ("loaded", eval_loaded, "BABE official test split (n=1000)"),
        ("clickbait", eval_clickbait, "Chakraborty held-out test split (n=3206)"),
        ("lean", eval_lean, "Baly media split, unseen outlets (n=1300)"),
    ):
        t = ev["test"]
        heads_summary[name] = {
            "selected": ev["selected"],
            "split": split_label,
            "accuracy": t["accuracy"],
            "macro_f1": t["macro_f1"],
            "ece": t["ece"],
            "majority_baseline_acc": t["majority_baseline_acc"],
            "tfidf_baseline_macro_f1": ev["tfidf_baseline_test"]["macro_f1"],
            "per_class_f1": t["per_class_f1"],
        }

    summary = {
        "model_version": az.version,
        "backbone": backbone,
        "encoder_int8_bytes": parity["int8_size_bytes"],
        "encoder_fp32_bytes": parity["fp32_size_bytes"],
        "teacher_agreement_n600": teacher_agree,
        "clustering": clustering,
        "lean_band": json.loads((HEADS / "band.json").read_text())["band"],
        "lean_outlet_level": lean_eval["outlet_level"],
        "lean_hybrid_test_macro_f1": lean_eval["hybrid_test"]["macro_f1"],
        "fp32_vs_int8_parity": {
            "embedding_cosine_mean": parity["embedding_cosine_mean"],
            "speedup": parity["speedup_int8_vs_fp32"],
            "min_label_agreement": min(v["label_agreement"] for v in parity["heads"].values()),
            "heads": parity["heads"],
        },
        "latency": latency,
        "backbone_ablation": ablation_prev,
        "heads": heads_summary,
    }
    (REPORTS / "metrics_summary.json").write_text(json.dumps(summary, indent=2))
    manifest = build_manifest(az, backbone, summary)
    print(f"Wrote models/MANIFEST.json (version {manifest['model_version']}) and reports/metrics_summary.json", flush=True)


if __name__ == "__main__":
    main()
