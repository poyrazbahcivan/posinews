"""Sentence encoder: a small transformer run through ONNX Runtime on CPU.

Loads the multi-task fine-tuned encoder at models/encoder/model_int8.onnx when
requested (cfg.name == "posinews-minilm-ft-v2"), otherwise loads a frozen
backbone from models/backbones/<name>/.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[2]
BACKBONES = ROOT / "models" / "backbones"
FT_DIR = ROOT / "models" / "encoder"

POOLING = {
    "all-MiniLM-L6-v2": "mean",
    "posinews-minilm-ft-v2": "mean",
    "bge-small-en-v1.5": "cls",
}


@dataclass
class EncoderConfig:
    name: str = "all-MiniLM-L6-v2"
    quantized: bool = True
    max_len: int = 128
    threads: int = 4


class Encoder:
    def __init__(self, cfg: EncoderConfig | None = None):
        self.cfg = cfg or EncoderConfig()
        ft = ROOT / "models" / "encoders" / self.cfg.name
        if (ft / "encoder.json").exists():  # our fine-tuned encoders
            import json as _json

            d = ft
            model = d / ("model_quantized.onnx" if self.cfg.quantized else "model.onnx")
            self._pool = _json.loads((d / "encoder.json").read_text()).get("pooling", "mean")
        elif self.cfg.name == "posinews-minilm-ft-v2" and (FT_DIR / "model_int8.onnx").exists():
            d = FT_DIR
            model = d / ("model_int8.onnx" if self.cfg.quantized else "model.onnx")
        else:
            d = BACKBONES / self.cfg.name
            model = d / ("model_quantized.onnx" if self.cfg.quantized else "model.onnx")
        if not model.exists():
            raise FileNotFoundError(f"{model} missing")
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tok.enable_truncation(self.cfg.max_len)
        self.tok.enable_padding(pad_id=0, pad_token="[PAD]")
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if self.cfg.threads:
            so.intra_op_num_threads = self.cfg.threads
        self.sess = ort.InferenceSession(str(model), so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.pooling = getattr(self, "_pool", None) or POOLING.get(self.cfg.name, "mean")
        self.dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        order = np.argsort([len(t) for t in texts])
        for s in range(0, len(texts), batch_size):
            idx = order[s : s + batch_size]
            enc = self.tok.encode_batch([texts[i] or " " for i in idx])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            hidden = self.sess.run(None, feed)[0]
            if self.pooling == "cls":
                emb = hidden[:, 0]
            else:
                m = mask[..., None].astype(np.float32)
                emb = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
            emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-12
            out[idx] = emb
        return out


_default: Encoder | None = None


def default_encoder() -> Encoder:
    global _default
    if _default is None:
        default_name = "posinews-minilm-ft-v2" if (FT_DIR / "model_int8.onnx").exists() else "all-MiniLM-L6-v2"
        _default = Encoder(EncoderConfig(name=os.environ.get("POSINEWS_BACKBONE", default_name)))
    return _default
