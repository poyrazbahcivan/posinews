"""Runtime analysis: one encoder pass, eight heads, plus loaded-term spans.

    from posinews.ml.analyze import Analyzer
    Analyzer().analyze(["Headline. Lead sentence."])
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .encoder import Encoder, EncoderConfig

ROOT = Path(__file__).resolve().parents[2]
HEADS_DIR = ROOT / "models" / "heads"
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]+")


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


class _Head:
    def __init__(self, d: dict):
        self.name, self.labels, self.kind = d["name"], d["labels"], d["kind"]
        self.T = float(d.get("temperature", 1.0))
        self.W = np.asarray(d["W"], np.float32)
        self.b = np.asarray(d["b"], np.float32)
        if self.kind == "mlp":
            self.W2 = np.asarray(d["W2"], np.float32)
            self.b2 = np.asarray(d["b2"], np.float32)
        self.meta = d.get("meta", {})

    def proba(self, X: np.ndarray) -> np.ndarray:
        if self.kind == "mlp":
            z = np.maximum(X @ self.W.T + self.b, 0) @ self.W2.T + self.b2
        else:
            z = X @ self.W.T + self.b
        if z.shape[1] == 1:  # binary sklearn heads store one logit
            z = np.concatenate([np.zeros_like(z), z], 1)
        return _softmax(z / self.T)


@dataclass
class Analysis:
    tone: str
    tone_p: dict
    impact: float          # P(uplifting) - P(distressing)
    intensity: float       # expected 0..3
    polarizing: float
    constructive: float
    topic: str
    topic_p: float
    lean: float            # P(right) - P(left)
    lean_p: dict
    loaded: float
    loaded_terms: list
    clickbait: float

    def to_dict(self) -> dict:
        return asdict(self)


HEAD_NAMES = ("tone", "intensity", "polarizing", "constructive", "topic", "lean", "loaded", "clickbait")


class Analyzer:
    def __init__(self, heads_dir: Path = HEADS_DIR, encoder: Encoder | None = None):
        self.heads = {}
        for n in HEAD_NAMES:
            p = heads_dir / f"{n}.json"
            if p.exists():
                self.heads[n] = _Head(json.loads(p.read_text()))
        missing = set(HEAD_NAMES) - set(self.heads)
        if missing:
            raise FileNotFoundError(f"missing heads: {sorted(missing)}; run the training pipeline")
        backbone = self.heads["tone"].meta.get("backbone", "all-MiniLM-L6-v2")
        self.encoder = encoder or Encoder(EncoderConfig(name=backbone, max_len=128))
        lex = json.loads((heads_dir / "loaded_lexicon.json").read_text())
        self.lexicon: dict[str, float] = lex["terms"]
        self.version = self._version(heads_dir)

    @staticmethod
    def _version(d: Path) -> str:
        import hashlib

        h = hashlib.sha1()
        for n in sorted(d.glob("*.json")):
            h.update(n.read_bytes())
        return "pn2-" + h.hexdigest()[:8]

    def loaded_terms(self, text: str) -> list[str]:
        seen, out = set(), []
        for w in WORD.findall(text):
            lw = w.lower()
            if lw in self.lexicon and lw not in seen:
                seen.add(lw)
                out.append(w)
        return out

    def embed(self, texts: list[str]) -> np.ndarray:
        return self.encoder.encode(texts)

    def from_embeddings(self, X: np.ndarray, titles: list[str]) -> list[Analysis]:
        P = {n: h.proba(X) for n, h in self.heads.items()}
        out = []
        tl, il = self.heads["tone"].labels, self.heads["topic"].labels
        for i, title in enumerate(titles):
            tp = dict(zip(tl, P["tone"][i].round(4).tolist()))
            lp = P["lean"][i]
            terms = self.loaded_terms(title)
            loaded = float(P["loaded"][i, 1])
            out.append(Analysis(
                tone=tl[int(P["tone"][i].argmax())],
                tone_p=tp,
                impact=round(tp["uplifting"] - tp["distressing"], 4),
                intensity=round(float(P["intensity"][i] @ np.arange(4)), 3),
                polarizing=round(float(P["polarizing"][i, 1]), 4),
                constructive=round(float(P["constructive"][i, 1]), 4),
                topic=il[int(P["topic"][i].argmax())],
                topic_p=round(float(P["topic"][i].max()), 4),
                lean=round(float(lp[2] - lp[0]), 4),
                lean_p=dict(zip(self.heads["lean"].labels, lp.round(4).tolist())),
                loaded=round(loaded, 4),
                loaded_terms=terms if loaded >= 0.5 or len(terms) >= 2 else [],
                clickbait=round(float(P["clickbait"][i, 1]), 4),
            ))
        return out

    def analyze(self, texts: list[str], titles: list[str] | None = None) -> tuple[np.ndarray, list[Analysis]]:
        X = self.embed(texts)
        return X, self.from_embeddings(X, titles or texts)

    def export_bundle(self) -> dict:
        """All heads in one JSON for the browser and the C engine."""
        return {
            "version": self.version,
            "backbone": self.heads["tone"].meta.get("backbone"),
            "heads": {n: {"labels": h.labels, "kind": h.kind, "T": h.T, "W": h.W.tolist(), "b": h.b.tolist(),
                          **({"W2": h.W2.tolist(), "b2": h.b2.tolist()} if h.kind == "mlp" else {})}
                      for n, h in self.heads.items()},
            "lexicon": self.lexicon,
        }
