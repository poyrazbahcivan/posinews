"""Multi-task fine-tuning of the sentence encoder on CPU, then ONNX int8 export.

One shared transformer, eight linear task heads trained jointly:
  tone, intensity, polarizing, constructive, topic  (teacher labels, train split)
  loaded (BABE train), clickbait (Chakraborty train), lean (Baly media train)
Each step draws one task (probability ~ sqrt of its size, so small tasks are not
drowned), label smoothing 0.05, AdamW with warmup + linear decay, layer-wise
learning rates (heads 30x encoder). The best epoch by validation score
(tone counts double: it is the product's core signal) is exported.

The exported encoder is then used like any frozen backbone: the light heads
are refitted and calibrated on its embeddings by the usual scripts, so every
runtime (Python, browser, C) keeps one head format.

  python -m training.finetune --base BAAI/bge-small-en-v1.5 --name pn-bge-ft --epochs 4
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import f1_score
from transformers import AutoModel, AutoTokenizer

from .label_teacher import TOPICS
from .prepare import ROOT, TABLES, teacher_table

OUT = ROOT / "models" / "encoders"
TEACHER = {"tone": ["uplifting", "neutral", "distressing"], "intensity": ["0", "1", "2", "3"],
           "polarizing": ["0", "1"], "constructive": ["0", "1"], "topic": TOPICS}
NCLS = {**{k: len(v) for k, v in TEACHER.items()}, "loaded": 2, "clickbait": 2, "lean": 3}
VAL_WEIGHT = {"tone": 2.0}
LOSS_WEIGHT = {"tone": 1.5, "intensity": 0.5, "topic": 0.7}


def load_tasks(max_lean: int, max_cb: int, seed: int) -> dict[str, dict[str, tuple[list[str], np.ndarray]]]:
    tasks: dict[str, dict] = {}
    df = teacher_table("sonnet")
    Y = np.stack([df[f].astype(str).map({l: i for i, l in enumerate(labels)}).to_numpy()
                  for f, labels in TEACHER.items()], 1)  # (n, 5): all teacher fields at once
    tasks["teacher"] = {sp: (df.text[df.split == sp].tolist(), Y[(df.split == sp).to_numpy()]) for sp in ("train", "valid")}
    for name, cap in (("loaded", None), ("clickbait", max_cb), ("lean", max_lean)):
        t = pd.read_parquet(TABLES / f"{name}.parquet")
        tasks[name] = {}
        for sp in ("train", "valid"):
            g = t[t.split == sp]
            if cap and sp == "train" and len(g) > cap:
                g = g.sample(cap, random_state=seed)
            tasks[name][sp] = (g.text.tolist(), g.label.to_numpy())
    return tasks


class MultiTask(nn.Module):
    def __init__(self, base: str, pooling: str):
        super().__init__()
        self.enc = AutoModel.from_pretrained(base)
        d = self.enc.config.hidden_size
        self.pooling = pooling
        self.heads = nn.ModuleDict({k: nn.Linear(d, n) for k, n in NCLS.items()})
        self.drop = nn.Dropout(0.1)

    def embed(self, ids, mask):
        h = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state
        if self.pooling == "cls":
            e = h[:, 0]
        else:
            m = mask.unsqueeze(-1).float()
            e = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
        return F.normalize(e, dim=-1)

    def forward(self, task, ids, mask):
        # scale normalised embeddings so linear heads see a usable logit range
        e = self.drop(self.embed(ids, mask)) * 20.0
        if task == "teacher":
            return {f: self.heads[f](e) for f in TEACHER}
        return {task: self.heads[task](e)}


def evaluate(model, tok, tasks, max_len, bs=128) -> dict[str, float]:
    model.eval()
    res = {}
    with torch.no_grad():
        for t, d in tasks.items():
            X, y = d["valid"]
            preds: dict[str, list] = {}
            for s in range(0, len(X), bs):
                b = tok(X[s:s + bs], padding=True, truncation=True, max_length=max_len, return_tensors="pt")
                for f, lg in model(t, b["input_ids"], b["attention_mask"]).items():
                    preds.setdefault(f, []).append(lg.argmax(-1).numpy())
            for j, (f, p) in enumerate(preds.items()):
                yy = y[:, j] if y.ndim == 2 else y
                res[f] = round(float(f1_score(yy, np.concatenate(p), average="macro")), 4)
    model.train()
    return res


def export_onnx(model: MultiTask, tok, out: Path, max_len: int) -> None:
    from onnxruntime.quantization import QuantType, quantize_dynamic

    out.mkdir(parents=True, exist_ok=True)
    enc = model.enc.eval()
    b = tok(["export sample text"], return_tensors="pt")
    args = (b["input_ids"], b["attention_mask"])
    names = ["input_ids", "attention_mask"]
    if "token_type_ids" in b:
        args = args + (b["token_type_ids"],)
        names.append("token_type_ids")

    class Wrap(nn.Module):
        def __init__(self, e):
            super().__init__()
            self.e = e

        def forward(self, input_ids, attention_mask, token_type_ids=None):
            kw = {"input_ids": input_ids, "attention_mask": attention_mask}
            if token_type_ids is not None:
                kw["token_type_ids"] = token_type_ids
            return self.e(**kw).last_hidden_state

    dyn = {n: {0: "batch", 1: "seq"} for n in names}
    dyn["last_hidden_state"] = {0: "batch", 1: "seq"}
    torch.onnx.export(Wrap(enc), args, str(out / "model.onnx"), input_names=names,
                      output_names=["last_hidden_state"], dynamic_axes=dyn, opset_version=17, dynamo=False)
    # per-channel weights with reduced range: fp32 embedding cosine 0.995 vs 0.971 per-tensor (bge-small, n=300)
    quantize_dynamic(str(out / "model.onnx"), str(out / "model_quantized.onnx"), weight_type=QuantType.QInt8,
                     per_channel=True, reduce_range=True)
    tok.backend_tokenizer.save(str(out / "tokenizer.json"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--pooling", default=None)
    ap.add_argument("--name", default="pn-bge-ft")
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=4e-5)
    ap.add_argument("--max-len", type=int, default=80)
    ap.add_argument("--max-lean", type=int, default=9000)
    ap.add_argument("--max-cb", type=int, default=8000)
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--seed", type=int, default=13)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    random.seed(a.seed)
    np.random.seed(a.seed)
    pooling = a.pooling or ("cls" if "bge" in a.base else "mean")
    tok = AutoTokenizer.from_pretrained(a.base)
    tasks = load_tasks(a.max_lean, a.max_cb, a.seed)
    model = MultiTask(a.base, pooling)
    sizes = {t: len(d["train"][0]) for t, d in tasks.items()}
    probs = {t: math.sqrt(n) for t, n in sizes.items()}
    z = sum(probs.values())
    probs = {t: p / z for t, p in probs.items()}
    steps_per_epoch = sum(sizes.values()) // a.bs
    total = steps_per_epoch * a.epochs
    # class weights for imbalanced teacher tasks (inverse sqrt frequency)
    cw = {}
    for t, d in tasks.items():
        ys = d["train"][1]
        cols = [(f, ys[:, j]) for j, f in enumerate(TEACHER)] if t == "teacher" else [(t, ys)]
        for f, yy in cols:
            cnt = np.bincount(yy, minlength=NCLS[f]).astype(np.float64) + 1
            w = (cnt.sum() / cnt) ** 0.5
            cw[f] = torch.tensor(w / w.mean(), dtype=torch.float32)
    head_params = list(model.heads.parameters())
    enc_params = list(model.enc.parameters())
    opt = torch.optim.AdamW([{"params": enc_params, "lr": a.lr}, {"params": head_params, "lr": a.lr * 30}], weight_decay=0.01)
    warm = int(0.06 * total)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / warm) * max(0.0, (total - s) / (total - warm)))
    order = {t: np.random.permutation(n) for t, n in sizes.items()}
    ptr = {t: 0 for t in sizes}
    names = list(probs)
    pv = np.array([probs[t] for t in names])
    history, best, best_state = [], -1.0, None
    t0 = time.time()
    model.train()
    print(f"{a.name}: {steps_per_epoch} steps/epoch x {a.epochs}; sizes {sizes}", flush=True)
    for step in range(total):
        t = names[np.random.choice(len(names), p=pv)]
        X, y = tasks[t]["train"]
        if ptr[t] + a.bs > sizes[t]:
            order[t] = np.random.permutation(sizes[t])
            ptr[t] = 0
        ix = order[t][ptr[t]:ptr[t] + a.bs]
        ptr[t] += a.bs
        b = tok([X[i] for i in ix], padding=True, truncation=True, max_length=a.max_len, return_tensors="pt")
        out = model(t, b["input_ids"], b["attention_mask"])
        yb = torch.as_tensor(y[ix])
        loss = 0.0
        for j, (f, lg) in enumerate(out.items()):
            target = yb[:, j] if yb.ndim == 2 else yb
            loss = loss + LOSS_WEIGHT.get(f, 1.0) * F.cross_entropy(lg, target, weight=cw[f], label_smoothing=0.05)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        if (step + 1) % 200 == 0:
            print(f"  step {step+1}/{total} loss[{t}]={loss.item():.3f} {time.time()-t0:.0f}s", flush=True)
        if (step + 1) % steps_per_epoch == 0:
            ev = evaluate(model, tok, tasks, a.max_len)
            score = sum(ev[k] * VAL_WEIGHT.get(k, 1.0) for k in ev) / sum(VAL_WEIGHT.get(k, 1.0) for k in ev)
            history.append({"epoch": (step + 1) // steps_per_epoch, "val_macro_f1": ev, "score": round(score, 4),
                            "seconds": round(time.time() - t0)})
            print(f"  epoch {history[-1]['epoch']}: score {score:.4f} {ev}", flush=True)
            if score > best:
                best = score
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    out = OUT / a.name
    export_onnx(model, tok, out, a.max_len)
    meta = {"name": a.name, "base_model": a.base, "pooling": pooling, "max_len": a.max_len, "dim": model.enc.config.hidden_size,
            "epochs": a.epochs, "best_score": round(best, 4), "history": history, "train_seconds": round(time.time() - t0),
            "task_sizes": sizes, "lr": a.lr, "batch": a.bs, "label_smoothing": 0.05}
    (out / "encoder.json").write_text(json.dumps(meta, indent=1))
    print("exported", out, "best", best, flush=True)


if __name__ == "__main__":
    main()
