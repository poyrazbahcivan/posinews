"""Shared training utilities for the classification heads.

A head is multinomial logistic regression (or a 1-hidden-layer MLP) on the
frozen 384-d sentence embedding. Heads are exported as plain float arrays
(JSON / .npz) so the exact same math runs in Python, the browser and C.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.neural_network import MLPClassifier

ROOT = Path(__file__).resolve().parents[1]
HEADS = ROOT / "models" / "heads"
REPORTS = ROOT / "reports"


def ece(probs: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error of the top-class probability."""
    conf = probs.max(1)
    pred = probs.argmax(1)
    edges = np.linspace(0, 1, bins + 1)
    e = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            e += m.mean() * abs((pred[m] == y[m]).mean() - conf[m].mean())
    return float(e)


def metrics(probs: np.ndarray, y: np.ndarray, labels: list[str]) -> dict:
    pred = probs.argmax(1)
    return {
        "n": int(len(y)),
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
        "per_class_f1": {l: round(float(f), 4) for l, f in zip(labels, f1_score(y, pred, average=None, labels=range(len(labels))))},
        "ece": round(ece(probs, y), 4),
        "confusion": confusion_matrix(y, pred, labels=range(len(labels))).tolist(),
        "majority_baseline_acc": round(float(np.bincount(y, minlength=len(labels)).max() / len(y)), 4),
    }


@dataclass
class Head:
    name: str
    labels: list[str]
    W: np.ndarray            # (C, D) or first layer (H, D) for mlp
    b: np.ndarray
    kind: str = "linear"     # linear | mlp
    W2: np.ndarray | None = None
    b2: np.ndarray | None = None
    temperature: float = 1.0
    meta: dict = field(default_factory=dict)

    def logits(self, X: np.ndarray) -> np.ndarray:
        if self.kind == "mlp":
            h = np.maximum(X @ self.W.T + self.b, 0)
            z = h @ self.W2.T + self.b2
        else:
            z = X @ self.W.T + self.b
        if len(self.labels) == 2 and z.shape[1] == 1:
            z = np.concatenate([np.zeros_like(z), z], 1)
        return z

    def proba(self, X: np.ndarray) -> np.ndarray:
        z = self.logits(X) / self.temperature
        z = z - z.max(1, keepdims=True)
        p = np.exp(z)
        return p / p.sum(1, keepdims=True)

    def save(self) -> Path:
        HEADS.mkdir(parents=True, exist_ok=True)
        d = {"name": self.name, "labels": self.labels, "kind": self.kind, "temperature": self.temperature,
             "W": self.W.round(6).tolist(), "b": self.b.round(6).tolist(), "meta": self.meta}
        if self.kind == "mlp":
            d["W2"] = self.W2.round(6).tolist()
            d["b2"] = self.b2.round(6).tolist()
        p = HEADS / f"{self.name}.json"
        p.write_text(json.dumps(d))
        return p

    @staticmethod
    def load(name: str, base: Path = HEADS) -> "Head":
        d = json.loads((base / f"{name}.json").read_text())
        h = Head(d["name"], d["labels"], np.array(d["W"], np.float32), np.array(d["b"], np.float32),
                 d["kind"], temperature=d.get("temperature", 1.0), meta=d.get("meta", {}))
        if h.kind == "mlp":
            h.W2 = np.array(d["W2"], np.float32)
            h.b2 = np.array(d["b2"], np.float32)
        return h


def from_sklearn(name: str, labels: list[str], clf) -> Head:
    if isinstance(clf, MLPClassifier):
        W2, b2 = clf.coefs_[1].T, clf.intercepts_[1]
        return Head(name, labels, clf.coefs_[0].T.astype(np.float32), clf.intercepts_[0].astype(np.float32),
                    "mlp", W2.astype(np.float32), b2.astype(np.float32))
    return Head(name, labels, clf.coef_.astype(np.float32), clf.intercept_.astype(np.float32))


def fit_temperature(head: Head, X: np.ndarray, y: np.ndarray) -> float:
    """Temperature scaling on validation data (Guo et al., 2017)."""
    z = head.logits(X)
    best, bt = 1e9, 1.0
    for t in np.exp(np.linspace(np.log(0.3), np.log(5), 80)):
        zz = z / t
        zz = zz - zz.max(1, keepdims=True)
        lp = zz - np.log(np.exp(zz).sum(1, keepdims=True))
        nll = -lp[np.arange(len(y)), y].mean()
        if nll < best:
            best, bt = nll, float(t)
    head.temperature = bt
    return bt


def train_select(name, labels, Xtr, ytr, Xva, yva, class_weight=None, try_mlp=True, seed=0):
    """Small grid over linear C and MLP width; pick by validation macro-F1."""
    cands = []
    for C in (0.25, 1.0, 4.0, 16.0):
        clf = LogisticRegression(C=C, max_iter=3000, class_weight=class_weight)
        t0 = time.time()
        clf.fit(Xtr, ytr)
        cands.append((f"linear C={C}", clf))
        print(f"    [{name}] linear C={C} {time.time()-t0:.0f}s", flush=True)
    if try_mlp:
        for hdim in (128, 256):
            clf = MLPClassifier(hidden_layer_sizes=(hdim,), alpha=1e-3, early_stopping=True,
                                validation_fraction=0.1, max_iter=60, random_state=seed)
            t0 = time.time()
            clf.fit(Xtr, ytr)
            cands.append((f"mlp h={hdim}", clf))
            print(f"    [{name}] mlp h={hdim} {time.time()-t0:.0f}s ({clf.n_iter_} it)", flush=True)
    scored = []
    print(f"    [{name}] grid fitted", flush=True)
    for desc, clf in cands:
        p = clf.predict_proba(Xva)
        scored.append((f1_score(yva, p.argmax(1), average="macro"), desc, clf))
    scored.sort(key=lambda t: -t[0])
    f1, desc, clf = scored[0]
    head = from_sklearn(name, labels, clf)
    head.meta["selected"] = desc
    head.meta["grid"] = {d: round(float(f), 4) for f, d, _ in scored}
    fit_temperature(head, Xva, yva)
    return head
