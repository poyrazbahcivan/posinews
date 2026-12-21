"""Same-event matching for story clustering.

A pair of articles is scored by a small logistic model over five features:
embedding cosine, Jaccard overlap of content words, Jaccard overlap of
capitalised names, count of shared names, and log time gap. Weights and the
decision threshold are fitted on Claude-labelled cross-outlet pairs in
training/calibrate_clustering.py and stored in models/heads/clustering.json.
"""
from __future__ import annotations

import math
import re

import numpy as np

STOP = set("this that they will have from with into their about under after amid over could more than when what says "
           "just first year last some here would other news live updates watch trump donald president report reports "
           "against during still".split())
CAP_STOP = {"the", "and", "for", "how", "why", "what", "new", "after", "says", "this", "that", "with", "from", "but",
            "who", "will", "can", "his", "her", "its", "our", "your", "watch", "live", "breaking", "opinion"}
FEATURES = ("cos", "word_jaccard", "name_jaccard", "shared_names", "log_hours")


def terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{4,}", text.lower()) if w not in STOP}


def names(text: str) -> set[str]:
    return {w.lower() for w in re.findall(r"\b[A-Z][a-zA-Z'\-]{2,}", text)} - CAP_STOP


def _jac(a: set, b: set) -> float:
    return len(a & b) / max(len(a | b), 1)


def compatible(a, b, cos):
    """Legacy anchor rule (kept for the ablation in calibrate_clustering)."""
    return cos >= .82 or len(a & b) >= 2


def pair_features(cos: float, a: dict, b: dict, hours: float) -> list[float]:
    """a/b are {'terms': set, 'names': set} from article_keys()."""
    return [float(cos), _jac(a["terms"], b["terms"]), _jac(a["names"], b["names"]),
            float(len(a["names"] & b["names"])), math.log1p(abs(hours))]


def article_keys(text: str) -> dict:
    return {"terms": terms(text), "names": names(text)}


class PairModel:
    def __init__(self, cfg: dict):
        m = cfg.get("pair_model") or {}
        self.coef = np.asarray(m.get("coef", [12.0, 0, 0, 0, 0]), float)
        self.icpt = float(m.get("intercept", -12.0 * float(cfg.get("threshold", 0.57))))
        self.threshold = float(m.get("threshold", 0.5))
        self.cos_floor = float(m.get("cos_floor", 0.35))

    def proba(self, F) -> np.ndarray:
        z = np.asarray(F, float) @ self.coef + self.icpt
        return 1.0 / (1.0 + np.exp(-z))
