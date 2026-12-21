"""Train a transformer-free hashed n-gram student for MCUs and browser extensions.

Exact feature hashing (32-bit FNV-1a, signed hashing trick, B=8192 buckets) is
replicated bit-for-bit in C99 (engine/src/student.c) so ESP32-C3, Cortex-M4, and
browser-extension WASM score raw headline strings with zero transformer dependency.

  OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.student
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

from posinews.ml.analyze import Analyzer
from training.heads import REPORTS, ece, metrics
from training.prepare import CACHE, ROOT, TABLES, teacher_table
from training.train_teacher import encode_labels

BUCKETS = 8192
MAX_BYTES = 256
FNV_OFFSET = 2166136261
FNV_PRIME = 16777619

STUDENT_HEADS = {
    "tone": ["uplifting", "neutral", "distressing"],
    "loaded": ["neutral", "loaded"],
    "clickbait": ["no", "yes"],
    "constructive": ["0", "1"],
    "polarizing": ["0", "1"],
    "lean": ["left", "center", "right"],
}


def fnv1a_32(data: bytes) -> int:
    h = FNV_OFFSET
    for b in data:
        h ^= b
        h = (h * FNV_PRIME) & 0xFFFFFFFF
    return h


def hash_features_py(text: str, buckets: int = BUCKETS) -> dict[int, float]:
    """Match engine/src/student.c byte-for-byte on ASCII/UTF-8 lowercase input."""
    raw = text.encode("utf-8", errors="ignore")[:MAX_BYTES]
    # ASCII lowercase only, identical to C tolower for [A-Z]
    buf = bytes(b + 32 if 65 <= b <= 90 else b for b in raw)

    # Extract alphanumeric ASCII words (length >= 2)
    words: list[bytes] = []
    cur = bytearray()
    for b in buf:
        if (97 <= b <= 122) or (48 <= b <= 57):
            cur.append(b)
        else:
            if len(cur) >= 2:
                words.append(bytes(cur))
            cur.clear()
    if len(cur) >= 2:
        words.append(bytes(cur))

    counts: dict[int, float] = {}

    def add(feat: bytes, weight: float) -> None:
        h = fnv1a_32(feat)
        idx = h & (buckets - 1)
        sign = 1.0 if ((h >> 31) & 1) == 0 else -1.0
        counts[idx] = counts.get(idx, 0.0) + sign * weight

    for i, w in enumerate(words):
        add(b"u:" + w, 1.0)
        if i + 1 < len(words):
            add(b"b:" + w + b"_" + words[i + 1], 1.2)
        # Char 3-grams and 4-grams within each word (capped to keep MCU cycle count tiny)
        nw = min(len(w), 12)
        if nw >= 3:
            pw = b"<" + w[:nw] + b">"
            for j in range(len(pw) - 2):
                add(b"c:" + pw[j : j + 3], 0.4)
            for j in range(len(pw) - 3):
                add(b"d:" + pw[j : j + 4], 0.4)

    if not counts:
        return counts
    norm = float(np.sqrt(sum(v * v for v in counts.values())))
    if norm > 1e-9:
        inv = 1.0 / norm
        for k in counts:
            counts[k] *= inv
    return counts


def vectorize(texts: list[str], buckets: int = BUCKETS) -> csr_matrix:
    rows, cols, vals = [], [], []
    for i, t in enumerate(texts):
        f = hash_features_py(t, buckets)
        for k, v in f.items():
            rows.append(i)
            cols.append(k)
            vals.append(v)
    return csr_matrix((np.asarray(vals, np.float32), (np.asarray(rows, np.int32), np.asarray(cols, np.int32))),
                      shape=(len(texts), buckets))


def fit_temperature_logits(logits: np.ndarray, y: np.ndarray) -> float:
    best_nll, best_t = 1e9, 1.0
    for t in np.exp(np.linspace(np.log(0.4), np.log(4.0), 50)):
        z = logits / t
        z = z - z.max(1, keepdims=True)
        lp = z - np.log(np.exp(z).sum(1, keepdims=True))
        nll = -lp[np.arange(len(y)), y].mean()
        if nll < best_nll:
            best_nll, best_t = float(nll), float(t)
    return best_t


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def quantize_row_int8(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    scales = np.maximum(np.abs(W).max(axis=1) / 127.0, 1e-9).astype(np.float32)
    q = np.clip(np.rint(W / scales[:, None]), -127, 127).astype(np.int8)
    return q, scales


def main() -> None:
    t0 = time.time()
    out_dir = ROOT / "models/student"
    out_dir.mkdir(parents=True, exist_ok=True)

    df_t = teacher_table("sonnet")
    opus = pd.concat([pd.read_json(p, lines=True) for p in sorted((ROOT / "data/labels").glob("teacher_opus_*.jsonl"))]
                     ).drop_duplicates("uid").set_index("uid")
    az = Analyzer()
    bb = az.encoder.cfg.name

    # Precompute hashed matrices once per dataset
    print("Hashing teacher corpus...", flush=True)
    Xt_all = vectorize(df_t.title.tolist())
    tr_t = df_t.split.to_numpy() == "train"
    va_t = df_t.split.to_numpy() == "valid"
    te_t = df_t.split.to_numpy() == "test"
    uids_te = df_t.uid[te_t].to_numpy()
    E_teacher_te = np.load(CACHE / f"teacher_corpus.{bb}.96.npy")[te_t]

    exported = {
        "version": f"pn2-student-b{BUCKETS}",
        "buckets": BUCKETS,
        "max_bytes": MAX_BYTES,
        "hash": "fnv1a-32 signed",
        "heads": {},
    }
    report = {
        "version": exported["version"],
        "buckets": BUCKETS,
        "max_bytes": MAX_BYTES,
        "teacher_model_version": az.version,
        "heads": {},
    }

    total_weight_bytes = 0

    for name in ("tone", "constructive", "polarizing"):
        labels = STUDENT_HEADS[name]
        y = encode_labels(df_t[name], labels)
        y_opus = encode_labels(opus.loc[uids_te, name], labels)
        clf = LogisticRegression(C=3.0, max_iter=500, class_weight="balanced", solver="lbfgs")
        clf.fit(Xt_all[tr_t], y[tr_t])
        z_va = clf.decision_function(Xt_all[va_t])
        z_te = clf.decision_function(Xt_all[te_t])
        if len(labels) == 2:
            z_va = np.c_[np.zeros(len(z_va)), z_va]
            z_te = np.c_[np.zeros(len(z_te)), z_te]
        T = fit_temperature_logits(z_va, y[va_t])
        W = clf.coef_.astype(np.float32)
        b = clf.intercept_.astype(np.float32)
        if len(labels) == 2 and W.shape[0] == 1:
            W = np.vstack([np.zeros((1, BUCKETS), np.float32), W])
            b = np.concatenate([[0.0], b]).astype(np.float32)
        q, s = quantize_row_int8(W)
        # Quantized evaluation
        W_hat = q.astype(np.float32) * s[:, None]
        p_q = softmax((Xt_all[te_t] @ W_hat.T + b) / T)
        p_full = az.heads[name].proba(E_teacher_te)
        m_gt = metrics(p_q, y_opus, labels)
        fidelity = float((p_q.argmax(1) == p_full.argmax(1)).mean())
        total_weight_bytes += q.size
        exported["heads"][name] = {
            "labels": labels,
            "temperature": round(T, 5),
            "scales": s.round(7).tolist(),
            "biases": b.round(7).tolist(),
            "weights_q8": q.tolist(),
        }
        report["heads"][name] = {
            "split": "Held-out test vs Opus labels (600 audit + 399 live 2026)",
            "int8_weight_bytes": int(q.size),
            "vs_ground_truth": m_gt,
            "fidelity_vs_full_model": round(fidelity, 4),
        }
        print(f"  student [{name:12s}] vs_opus F1={m_gt['macro_f1']:.4f} acc={m_gt['accuracy']:.4f} | fidelity={fidelity:.4f}", flush=True)

    for name, table_name, cw in (("loaded", "loaded", "balanced"), ("clickbait", "clickbait", None), ("lean", "lean", "balanced")):
        labels = STUDENT_HEADS[name]
        df = pd.read_parquet(TABLES / f"{table_name}.parquet")
        X = vectorize(df.text.tolist())
        y = df.label.to_numpy()
        tr = df.split.to_numpy() == "train"
        va = df.split.to_numpy() == "valid"
        te = df.split.to_numpy() == "test"
        clf = LogisticRegression(C=3.0 if name != "lean" else 2.0, max_iter=500, class_weight=cw, solver="lbfgs")
        clf.fit(X[tr], y[tr])
        z_va = clf.decision_function(X[va])
        if len(labels) == 2:
            z_va = np.c_[np.zeros(len(z_va)), z_va]
        T = fit_temperature_logits(z_va, y[va])
        W = clf.coef_.astype(np.float32)
        b = clf.intercept_.astype(np.float32)
        if len(labels) == 2 and W.shape[0] == 1:
            W = np.vstack([np.zeros((1, BUCKETS), np.float32), W])
            b = np.concatenate([[0.0], b]).astype(np.float32)
        q, s = quantize_row_int8(W)
        W_hat = q.astype(np.float32) * s[:, None]
        p_q = softmax((X[te] @ W_hat.T + b) / T)
        m_gt = metrics(p_q, y[te], labels)

        # Fidelity vs full ONNX+heads on held-out test set
        L = {"loaded": 96, "clickbait": 48, "lean": 160}[name]
        E_te = np.load(CACHE / f"{table_name}.{bb}.{L}.npy")[te]
        p_full = az.heads[name].proba(E_te)
        fidelity = float((p_q.argmax(1) == p_full.argmax(1)).mean())
        total_weight_bytes += q.size
        exported["heads"][name] = {
            "labels": labels,
            "temperature": round(T, 5),
            "scales": s.round(7).tolist(),
            "biases": b.round(7).tolist(),
            "weights_q8": q.tolist(),
        }
        report["heads"][name] = {
            "split": f"{table_name} held-out test (n={int(te.sum())})",
            "int8_weight_bytes": int(q.size),
            "vs_ground_truth": m_gt,
            "fidelity_vs_full_model": round(fidelity, 4),
        }
        print(f"  student [{name:12s}] test F1={m_gt['macro_f1']:.4f} acc={m_gt['accuracy']:.4f} | fidelity={fidelity:.4f}", flush=True)

    # For binary heads we store 1 active row in C, or 2 rows here for uniform layout; note exact byte count
    report["total_int8_weight_bytes"] = int(total_weight_bytes)
    report["train_seconds"] = round(time.time() - t0, 1)

    (out_dir / "student_int8.json").write_text(json.dumps(exported, separators=(",", ":")))
    (REPORTS / "eval_student.json").write_text(json.dumps(report, indent=2))
    print(f"Saved models/student/student_int8.json ({total_weight_bytes} int8 weight bytes) in {report['train_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
