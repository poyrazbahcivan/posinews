"""Turn raw datasets into (text, label, split) tables and cache their embeddings.

Every text is built the way production sees it: headline + RSS-style lead, so
there is no train/serve skew (an article body is never available at serving).

  python -m training.prepare --backbone all-MiniLM-L6-v2
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from posinews.ml.encoder import Encoder, EncoderConfig

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache" / "emb"
TABLES = ROOT / "data" / "tables"


def text_of(title: str, lead: str | None) -> str:
    title = (title or "").strip()
    lead = (lead or "").strip()
    return f"{title}. {lead}" if lead else title


def lean_table() -> pd.DataFrame:
    """Article-Bias-Prediction (Baly et al., EMNLP 2020). Media-based split:
    test outlets never appear in training, so the model cannot win by
    memorising an outlet's house style."""
    jd = RAW / "baly" / "data" / "jsons"
    rows = []
    for split in ("train", "valid", "test"):
        ids = pd.read_csv(RAW / "baly" / "data" / "splits" / "media" / f"{split}.tsv", sep="\t")
        for i in ids.ID:
            j = json.load(open(jd / f"{i}.json"))
            lead = " ".join(j["content_original"].split()[:60])
            rows.append({"id": i, "text": text_of(j["title"], lead), "label": int(j["bias"]),
                         "split": split, "source": j["source"], "topic": j["topic"]})
    return pd.DataFrame(rows)


def loaded_table() -> pd.DataFrame:
    """BABE (Spinde et al., 2021): expert sentence-level media-bias labels."""
    tr = pd.read_parquet(RAW / "babe_train.parquet").assign(split="train")
    te = pd.read_parquet(RAW / "babe_test.parquet").assign(split="test")
    df = pd.concat([tr, te], ignore_index=True)
    df = df[df.label.isin([0, 1])]
    # carve validation out of train, stratified, fixed seed
    rng = np.random.default_rng(3)
    trn = df.index[df.split == "train"].to_numpy()
    val = rng.choice(trn, size=int(0.12 * len(trn)), replace=False)
    df.loc[val, "split"] = "valid"
    return pd.DataFrame({"id": df.uuid, "text": df.text, "label": df.label.astype(int), "split": df.split,
                         "biased_words": df.biased_words, "outlet": df.outlet})


def clickbait_table() -> pd.DataFrame:
    """Chakraborty et al. (2016) clickbait headlines (MIT licence mirror)."""
    df = pd.read_csv(RAW / "clickbait.csv").dropna()
    rng = np.random.default_rng(5)
    r = rng.random(len(df))
    split = np.where(r < 0.8, "train", np.where(r < 0.9, "valid", "test"))
    return pd.DataFrame({"id": [f"cb{i}" for i in range(len(df))], "text": df.title, "label": df.clickbait.astype(int), "split": split})


def teacher_table(model: str = "sonnet") -> pd.DataFrame:
    """Corpus + teacher labels. Split by uid hash so it is stable as labels grow."""
    c = pd.read_parquet(ROOT / "data" / "labels" / "corpus.parquet")
    lab = pd.read_json(ROOT / "data" / "labels" / f"teacher_{model}.jsonl", lines=True)
    df = c.merge(lab, on="uid")
    audit = set(pd.read_csv(ROOT / "data" / "labels" / "audit_uids.csv").uid)
    live = ROOT / "data" / "labels" / "live_test_uids.csv"
    if live.exists():  # temporal hold-out of the newest live articles
        audit |= set(pd.read_csv(live).uid)
    h = df.uid.map(lambda u: (hash(u) % 1000) if False else int(u[1:]) * 2654435761 % 1000)
    df["split"] = np.where(df.uid.isin(audit), "test", np.where(h < 100, "valid", "train"))
    df["text"] = [text_of(t, s) for t, s in zip(df.title, df.summary)]
    return df


def embed(name: str, texts: list[str], backbone: str, max_len: int) -> np.ndarray:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{name}.{backbone}.{max_len}.npy"
    if p.exists():
        arr = np.load(p)
        if len(arr) == len(texts):
            return arr
    enc = Encoder(EncoderConfig(name=backbone, quantized=True, max_len=max_len))
    t = time.time()
    arr = enc.encode(texts, batch_size=64).astype(np.float32)
    print(f"  embedded {name}: {len(texts)} texts in {time.time()-t:.0f}s", flush=True)
    np.save(p, arr)
    return arr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="all-MiniLM-L6-v2")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    TABLES.mkdir(parents=True, exist_ok=True)
    builders = {"lean": (lean_table, 160), "loaded": (loaded_table, 96), "clickbait": (clickbait_table, 48)}
    for name, (fn, L) in builders.items():
        if a.only and name not in a.only:
            continue
        p = TABLES / f"{name}.parquet"
        df = pd.read_parquet(p) if p.exists() else fn()
        df.to_parquet(p)
        print(name, len(df), df.groupby("split").size().to_dict(), flush=True)
        embed(name, df.text.tolist(), a.backbone, L)


if __name__ == "__main__":
    main()
