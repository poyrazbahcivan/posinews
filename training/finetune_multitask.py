"""End-to-end multi-task fine-tuning of all-MiniLM-L6-v2 for PosiNews v2.

Trains the shared sentence encoder (mean pooling + L2 normalization, 384-d) jointly
on all 8 tasks while keeping ALL official held-out test splits strictly untouched:
  - Teacher corpus train split (n=6,968): tone, intensity, polarizing, constructive, topic
  - Extra HuffPost CC BY 4.0 topic headlines (deduplicated against corpus)
  - BABE train split: loaded language (class-weighted)
  - Chakraborty train split: clickbait
  - Baly media-split train: political lean (class-weighted) + Gradient Reversal Layer
    against training outlet ID to reduce publisher-style memorization

Exports the best validation checkpoint to:
  models/encoder/model.onnx          (opset 14, onnxruntime-web compatible)
  models/encoder/model_int8.onnx     (dynamic QUInt8 quantized)
  models/encoder/tokenizer.json
  models/encoder/encoder.json

  OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.finetune_multitask
"""
from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import f1_score
from torch.autograd import Function
from transformers import AutoModel, AutoTokenizer

from training.label_teacher import TOPICS
from training.prepare import RAW, ROOT, TABLES, teacher_table, text_of
from training.train_teacher import FIELDS, encode_labels

BASE_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
OUT_DIR = ROOT / "models" / "encoder"
MODEL_NAME = "posinews-minilm-ft-v2"
MAX_LEN = 64

HUFFPOST_TOPIC_MAP = {
    "POLITICS": "politics",
    "U.S. NEWS": "politics",
    "WORLD NEWS": "world",
    "THE WORLDPOST": "world",
    "WORLDPOST": "world",
    "BUSINESS": "business",
    "MONEY": "business",
    "SCIENCE": "science_tech",
    "TECH": "science_tech",
    "HEALTHY LIVING": "health",
    "WELLNESS": "health",
    "GREEN": "environment",
    "ENVIRONMENT": "environment",
    "CRIME": "crime_justice",
    "EDUCATION": "society",
    "IMPACT": "society",
    "BLACK VOICES": "society",
    "LATINO VOICES": "society",
    "QUEER VOICES": "society",
    "WOMEN": "society",
    "RELIGION": "society",
    "ARTS": "culture",
    "ARTS & CULTURE": "culture",
    "CULTURE & ARTS": "culture",
    "ENTERTAINMENT": "culture",
    "COMEDY": "culture",
    "MEDIA": "culture",
    "SPORTS": "sports",
    "STYLE & BEAUTY": "lifestyle",
    "STYLE": "lifestyle",
    "FOOD & DRINK": "lifestyle",
    "TRAVEL": "lifestyle",
    "PARENTING": "lifestyle",
    "PARENTS": "lifestyle",
    "HOME & LIVING": "lifestyle",
    "TASTE": "lifestyle",
    "WEDDINGS": "lifestyle",
}


class GradReverseFn(Function):
    @staticmethod
    def forward(ctx, x, lambd):
        ctx.lambd = lambd
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad_output):
        return -ctx.lambd * grad_output, None


def grad_reverse(x: torch.Tensor, lambd: float = 0.15) -> torch.Tensor:
    return GradReverseFn.apply(x, lambd)


class MultiTaskMiniLM(nn.Module):
    def __init__(self, base_name: str, task_dims: dict[str, int], n_outlets: int, grl_lambda: float = 0.15):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base_name)
        dim = self.encoder.config.hidden_size
        self.drop = nn.Dropout(0.1)
        self.heads = nn.ModuleDict({k: nn.Linear(dim, v) for k, v in task_dims.items()})
        self.outlet_adv = nn.Linear(dim, n_outlets)
        self.grl_lambda = grl_lambda

    def encode(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).float()
        emb = (out * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
        return F.normalize(emb, p=2, dim=1)

    def forward_task(self, task: str, input_ids: torch.Tensor, attention_mask: torch.Tensor):
        emb = self.encode(input_ids, attention_mask)
        z = self.heads[task](self.drop(emb))
        if task == "lean" and self.training:
            adv = self.outlet_adv(grad_reverse(emb, self.grl_lambda))
            return z, adv
        return z, None


def load_extra_huffpost(existing_titles: set[str], per_topic: int = 1100, seed: int = 42) -> tuple[list[str], np.ndarray]:
    rng = random.Random(seed)
    by_topic: dict[str, list[str]] = {t: [] for t in TOPICS}
    t2i = {t: i for i, t in enumerate(TOPICS)}
    with (RAW / "huffpost.json").open() as f:
        for line in f:
            row = json.loads(line)
            cat = row.get("category", "")
            topic = HUFFPOST_TOPIC_MAP.get(cat)
            if not topic:
                continue
            hl = (row.get("headline") or "").strip()
            if not hl or hl.lower() in existing_titles:
                continue
            by_topic[topic].append(text_of(hl, row.get("short_description", "")))
    texts, labels = [], []
    for t in TOPICS:
        items = by_topic[t]
        rng.shuffle(items)
        picked = items[:per_topic]
        texts.extend(picked)
        labels.extend([t2i[t]] * len(picked))
    return texts, np.asarray(labels, dtype=np.int64)


def class_weights(y: np.ndarray, num_classes: int) -> torch.Tensor:
    counts = np.bincount(y, minlength=num_classes).astype(np.float32)
    counts = np.maximum(counts, 1.0)
    w = counts.sum() / (num_classes * counts)
    w = np.clip(w, 0.5, 4.0)
    return torch.tensor(w, dtype=torch.float32)


def pretokenize(tok, texts: list[str], max_len: int = MAX_LEN) -> tuple[torch.Tensor, torch.Tensor]:
    enc = tok(texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
    return enc["input_ids"], enc["attention_mask"]


@torch.no_grad()
def eval_val(model: MultiTaskMiniLM, val_sets: dict, batch_size: int = 128) -> dict[str, float]:
    model.eval()
    scores = {}
    for task, (ids, mask, y) in val_sets.items():
        preds = []
        for s in range(0, len(y), batch_size):
            z, _ = model.forward_task(task, ids[s : s + batch_size], mask[s : s + batch_size])
            preds.append(z.argmax(dim=1).cpu().numpy())
        p = np.concatenate(preds)
        scores[task] = round(float(f1_score(y, p, average="macro")), 4)
    model.train()
    return scores


def export_onnx_int8(encoder_module: nn.Module, base_tok_dir: Path, meta: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    encoder_module.eval()

    class _Wrap(nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, input_ids, attention_mask):
            return self.m(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state

    wrap = _Wrap(encoder_module).cpu()
    dummy_ids = torch.ones((2, 16), dtype=torch.long)
    dummy_mask = torch.ones((2, 16), dtype=torch.long)
    fp32_path = OUT_DIR / "model.onnx"
    int8_path = OUT_DIR / "model_int8.onnx"

    torch.onnx.export(
        wrap,
        (dummy_ids, dummy_mask),
        str(fp32_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["last_hidden_state"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "last_hidden_state": {0: "batch", 1: "seq"},
        },
        opset_version=14,
        dynamo=False,
    )

    from onnxruntime.quantization import QuantType, quantize_dynamic

    quantize_dynamic(str(fp32_path), str(int8_path), weight_type=QuantType.QUInt8)
    # Remove large fp32 intermediate to keep disk lean? Keep it for parity checks.
    shutil.copy2(base_tok_dir / "tokenizer.json", OUT_DIR / "tokenizer.json")
    (OUT_DIR / "encoder.json").write_text(json.dumps(meta, indent=2))
    print(f"Exported {int8_path} ({int8_path.stat().st_size / 1e6:.2f} MB)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--unfreeze-layers", type=int, default=6, help="Number of top transformer layers to unfreeze (6 = all)")
    ap.add_argument("--extra-topic-per-class", type=int, default=600)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    torch.set_num_threads(4)
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    print(f"Loading tokenizer & data (epochs={args.epochs}, lr={args.lr}, unfreeze={args.unfreeze_layers})...", flush=True)
    tok = AutoTokenizer.from_pretrained(BASE_MODEL)

    # 1. Teacher corpus (strictly keep test split out)
    df_t = teacher_table("sonnet")
    existing_titles = set(df_t.title.str.lower().str.strip().tolist())
    t_tr = df_t[df_t.split == "train"].reset_index(drop=True)
    t_va = df_t[df_t.split == "valid"].reset_index(drop=True)

    # 2. Extra HuffPost topic data (deduplicated against all teacher items incl. test)
    hp_texts, hp_y = load_extra_huffpost(existing_titles, per_topic=args.extra_topic_per_class, seed=args.seed)
    print(f"  extra HuffPost topic items: {len(hp_texts)}", flush=True)

    # 3. Supervised datasets (strictly media split for lean)
    df_loaded = pd.read_parquet(TABLES / "loaded.parquet")
    df_cb = pd.read_parquet(TABLES / "clickbait.parquet")
    df_lean = pd.read_parquet(TABLES / "lean.parquet")

    # Map training outlet IDs for adversarial GRL debiasing
    lean_tr = df_lean[df_lean.split == "train"].reset_index(drop=True)
    lean_va = df_lean[df_lean.split == "valid"].reset_index(drop=True)
    outlets = sorted(lean_tr.source.unique().tolist())
    o2i = {o: i for i, o in enumerate(outlets)}
    lean_tr_outlet = np.array([o2i[o] for o in lean_tr.source], dtype=np.int64)

    # Subsample clickbait train to keep task balance fast and strong
    cb_tr = df_cb[df_cb.split == "train"].sample(n=min(10000, (df_cb.split == "train").sum()), random_state=args.seed).reset_index(drop=True)
    cb_va = df_cb[df_cb.split == "valid"].reset_index(drop=True)
    ld_tr = df_loaded[df_loaded.split == "train"].reset_index(drop=True)
    ld_va = df_loaded[df_loaded.split == "valid"].reset_index(drop=True)

    print("Pre-tokenizing...", flush=True)
    t_tr_ids, t_tr_m = pretokenize(tok, t_tr.text.tolist())
    t_va_ids, t_va_m = pretokenize(tok, t_va.text.tolist())
    hp_ids, hp_m = pretokenize(tok, hp_texts)
    ld_tr_ids, ld_tr_m = pretokenize(tok, ld_tr.text.tolist())
    ld_va_ids, ld_va_m = pretokenize(tok, ld_va.text.tolist())
    cb_tr_ids, cb_tr_m = pretokenize(tok, cb_tr.text.tolist())
    cb_va_ids, cb_va_m = pretokenize(tok, cb_va.text.tolist())
    ln_tr_ids, ln_tr_m = pretokenize(tok, lean_tr.text.tolist())
    ln_va_ids, ln_va_m = pretokenize(tok, lean_va.text.tolist())

    task_dims = {
        "tone": 3,
        "intensity": 4,
        "polarizing": 2,
        "constructive": 2,
        "topic": len(TOPICS),
        "loaded": 2,
        "clickbait": 2,
        "lean": 3,
    }

    # Build train batches list per epoch (balanced task sampling)
    t_labels = {k: torch.tensor(encode_labels(t_tr[k], FIELDS[k]), dtype=torch.long) for k in FIELDS}
    ld_y_tr = torch.tensor(ld_tr.label.to_numpy(), dtype=torch.long)
    cb_y_tr = torch.tensor(cb_tr.label.to_numpy(), dtype=torch.long)
    ln_y_tr = torch.tensor(lean_tr.label.to_numpy(), dtype=torch.long)
    ln_o_tr = torch.tensor(lean_tr_outlet, dtype=torch.long)
    hp_y_tr = torch.tensor(hp_y, dtype=torch.long)

    val_sets = {
        "tone": (t_va_ids, t_va_m, encode_labels(t_va["tone"], FIELDS["tone"])),
        "intensity": (t_va_ids, t_va_m, encode_labels(t_va["intensity"], FIELDS["intensity"])),
        "polarizing": (t_va_ids, t_va_m, encode_labels(t_va["polarizing"], FIELDS["polarizing"])),
        "constructive": (t_va_ids, t_va_m, encode_labels(t_va["constructive"], FIELDS["constructive"])),
        "topic": (t_va_ids, t_va_m, encode_labels(t_va["topic"], FIELDS["topic"])),
        "loaded": (ld_va_ids, ld_va_m, ld_va.label.to_numpy()),
        "clickbait": (cb_va_ids, cb_va_m, cb_va.label.to_numpy()),
        "lean": (ln_va_ids, ln_va_m, lean_va.label.to_numpy()),
    }

    # Class-weighted losses
    losses = {
        "tone": nn.CrossEntropyLoss(weight=class_weights(t_labels["tone"].numpy(), 3), label_smoothing=0.05),
        "intensity": nn.CrossEntropyLoss(label_smoothing=0.03),
        "polarizing": nn.CrossEntropyLoss(weight=class_weights(t_labels["polarizing"].numpy(), 2)),
        "constructive": nn.CrossEntropyLoss(weight=class_weights(t_labels["constructive"].numpy(), 2)),
        "topic": nn.CrossEntropyLoss(label_smoothing=0.03),
        "loaded": nn.CrossEntropyLoss(weight=class_weights(ld_y_tr.numpy(), 2)),
        "clickbait": nn.CrossEntropyLoss(),
        "lean": nn.CrossEntropyLoss(weight=class_weights(ln_y_tr.numpy(), 3), label_smoothing=0.05),
    }
    adv_loss_fn = nn.CrossEntropyLoss()

    model = MultiTaskMiniLM(BASE_MODEL, task_dims, n_outlets=len(outlets), grl_lambda=0.15)
    if args.unfreeze_layers < 6:
        for p in model.encoder.embeddings.parameters():
            p.requires_grad = False
        layers = model.encoder.encoder.layer
        for l in layers[: 6 - args.unfreeze_layers]:
            for p in l.parameters():
                p.requires_grad = False

    enc_params = [p for n, p in model.encoder.named_parameters() if p.requires_grad]
    head_params = list(model.heads.parameters()) + list(model.outlet_adv.parameters())
    opt = torch.optim.AdamW([
        {"params": enc_params, "lr": args.lr, "weight_decay": 0.01},
        {"params": head_params, "lr": args.lr * 10.0, "weight_decay": 0.01},
    ])

    def epoch_batches(bs: int):
        batches = []
        # Teacher joint batches (all 5 teacher heads share one encoder pass!)
        idx_t = torch.randperm(len(t_tr))
        for s in range(0, len(t_tr), bs):
            batches.append(("teacher", idx_t[s : s + bs]))
        # Extra HuffPost topic (cap ~60 batches/epoch for speed)
        idx_h = torch.randperm(len(hp_texts))[: min(len(hp_texts), 60 * bs)]
        for s in range(0, len(idx_h), bs):
            batches.append(("huffpost", idx_h[s : s + bs]))
        # BABE loaded (upsample 2x to balance teacher size)
        for _ in range(2):
            idx_l = torch.randperm(len(ld_tr))
            for s in range(0, len(ld_tr), bs):
                batches.append(("loaded", idx_l[s : s + bs]))
        # Clickbait (sample ~40 batches/epoch)
        idx_c = torch.randperm(len(cb_tr))[: min(len(cb_tr), 40 * bs)]
        for s in range(0, len(idx_c), bs):
            batches.append(("clickbait", idx_c[s : s + bs]))
        # Lean (sample ~55 batches/epoch so unseen outlets generalize without dominating)
        idx_ln = torch.randperm(len(lean_tr))[: min(len(lean_tr), 55 * bs)]
        for s in range(0, len(idx_ln), bs):
            batches.append(("lean", idx_ln[s : s + bs]))
        random.shuffle(batches)
        return batches

    total_steps = args.epochs * len(epoch_batches(args.batch_size))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(total_steps, 1))

    best_score = -1.0
    best_state = None
    best_val = {}
    history = []

    print(f"Starting training: {args.epochs} epochs, ~{total_steps // args.epochs} steps/epoch", flush=True)
    t_start = time.time()
    for ep in range(1, args.epochs + 1):
        t0 = time.time()
        batches = epoch_batches(args.batch_size)
        run_loss = 0.0
        for step, (kind, idx) in enumerate(batches, 1):
            opt.zero_grad()
            if kind == "teacher":
                emb = model.encode(t_tr_ids[idx], t_tr_m[idx])
                h = model.drop(emb)
                loss = sum(losses[k](model.heads[k](h), t_labels[k][idx]) for k in FIELDS) / len(FIELDS)
            elif kind == "huffpost":
                z, _ = model.forward_task("topic", hp_ids[idx], hp_m[idx])
                loss = 0.7 * losses["topic"](z, hp_y_tr[idx])
            elif kind == "loaded":
                z, _ = model.forward_task("loaded", ld_tr_ids[idx], ld_tr_m[idx])
                loss = losses["loaded"](z, ld_y_tr[idx])
            elif kind == "clickbait":
                z, _ = model.forward_task("clickbait", cb_tr_ids[idx], cb_tr_m[idx])
                loss = 0.6 * losses["clickbait"](z, cb_y_tr[idx])
            else:  # lean + GRL outlet debiasing
                z, adv = model.forward_task("lean", ln_tr_ids[idx], ln_tr_m[idx])
                loss = losses["lean"](z, ln_y_tr[idx]) + 0.15 * adv_loss_fn(adv, ln_o_tr[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            run_loss += float(loss.item())
            if step % 100 == 0:
                print(f"  ep {ep} step {step}/{len(batches)} loss={run_loss/step:.4f} elapsed={time.time()-t0:.0f}s", flush=True)

        val_scores = eval_val(model, val_sets)
        mean_val = float(np.mean(list(val_scores.values())))
        rec = {"epoch": ep, "seconds": round(time.time() - t0, 1), "train_loss": round(run_loss / len(batches), 4),
               "val_macro_f1": val_scores, "mean_val_macro_f1": round(mean_val, 4)}
        history.append(rec)
        print(f"EPOCH {ep} ({rec['seconds']}s): mean_val={mean_val:.4f} {val_scores}", flush=True)
        if mean_val > best_score:
            best_score = mean_val
            best_val = val_scores
            best_state = {k: v.cpu().clone() for k, v in model.encoder.state_dict().items()}

    model.encoder.load_state_dict(best_state)
    meta = {
        "name": MODEL_NAME,
        "base_model": BASE_MODEL,
        "fine_tuned": True,
        "pooling": "mean",
        "max_len": MAX_LEN,
        "dim": 384,
        "epochs": args.epochs,
        "unfreeze_layers": args.unfreeze_layers,
        "extra_huffpost_topic_items": len(hp_texts),
        "grl_outlet_debias_lambda": 0.15,
        "best_mean_val_macro_f1": round(best_score, 4),
        "best_val_macro_f1": best_val,
        "train_seconds": round(time.time() - t_start, 1),
    }
    export_onnx_int8(model.encoder, ROOT / "models/backbones/all-MiniLM-L6-v2", meta)
    (ROOT / "reports/finetune_history.json").write_text(json.dumps({"meta": meta, "history": history}, indent=2))
    print(f"Done in {meta['train_seconds']}s. Best mean_val={best_score:.4f}", flush=True)


if __name__ == "__main__":
    main()
