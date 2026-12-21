# PosiNews v2 Model Card

Model version: `pn2-7d180dcb`
Runtime backbone: `all-MiniLM-L6-v2` (int8 dynamic quantized ONNX, 22.97 MB)
Student version: `pn2-student-b8192` (FNV-1a signed feature hashing, B=8192 buckets, ~83 KB RISC-V `.text`)

## Intended use
PosiNews v2 scores English news headlines and short RSS leads locally on CPU, WebAssembly, or microcontrollers for:
1. Emotional tone (`uplifting`, `neutral`, `distressing`) and net emotional impact.
2. Emotional intensity (`0` to `3`), polarizing framing, and constructive/solutions framing.
3. Article topic (11 categories).
4. Loaded language (plus lexicon-highlighted trigger terms) and clickbait framing.
5. Estimated political lean (`left`, `center`, `right`) aggregated across outlets.
6. Contextual brand-suitability scoring (`POST /v1/suitability`).

It does NOT evaluate factual accuracy, verify claims, replace journalism, or diagnose mental health conditions.

## Architecture
- **Full path (CPU & browser):** `all-MiniLM-L6-v2` int8 ONNX encoder (mean pooling, L2-normalized 384-d embedding) feeding 8 independent calibrated heads (multinomial logistic regression or 1-hidden-layer ReLU MLP with post-hoc temperature scaling, Guo et al. 2017). The same 8 heads run in Python, native C99 (`engine/src/heads.c`), and browser WebAssembly (`heads.wasm`).
- **Transformer-free student path (MCUs & browser extension):** ASCII-lowercased word unigrams, word bigrams, and word-bounded char 3- and 4-grams hashed via 32-bit FNV-1a (signed hashing trick, B=8192 buckets) into per-row symmetric int8 linear heads. Runs from raw headline text with zero transformer dependency.

## Training and evaluation data
| Head(s) | Dataset | Split | License / Status |
|---|---|---|---|
| `tone`, `intensity`, `polarizing`, `constructive`, `topic` | PosiNews teacher corpus (8,340 headlines: 1,154 live RSS, 6,286 HuffPost, 900 Baly) labeled by Claude Sonnet | 6,968 train / 772 valid / 600 held-out audit labeled independently by Claude Opus | HuffPost CC BY 4.0; Claude teacher labels permitted for non-competing classifiers; see `docs/DATASHEET.md` |
| `loaded` | BABE (Spinde et al., 2021) | Official train (12% valid carved) / test (n=1,000) | Research license (believed CC BY-NC-SA; verify before commercial use) |
| `clickbait` | Chakraborty et al. (2016) | 80/10/10 fixed-seed split, test (n=3,206) | MIT license mirror |
| `lean` | Article-Bias-Prediction (Baly et al., EMNLP 2020) | Official **media split** (unseen test outlets, n=1,300) | Research dataset (AllSides-derived labels) |

## Commercial-use caveat (important)
Before charging money, selling API access, or serving commercial ads, **retrain the `lean` and `loaded` heads** on commercially licensed data or self-annotated labels. Both Baly/AllSides and BABE are research datasets, and AllSides has objected publicly to unlicensed commercial use of its ratings (see `docs/RESEARCH.md`).

## Held-out evaluation results (MiniLM-L6 int8)
| Head | Model | Split | Acc | Macro-F1 | Majority acc | TF-IDF F1 | ECE |
|---|---|---|---:|---:|---:|---:|---:|
| `tone` | MLP h=256 | 600-item Opus audit | 0.680 | 0.658 | 0.532 | 0.620 | 0.027 |
| `intensity` | MLP h=128 | 600-item Opus audit | 0.655 | 0.601 | 0.505 | 0.499 | 0.066 |
| `polarizing` | Linear C=1.0 | 600-item Opus audit | 0.865 | 0.832 | 0.742 | 0.827 | 0.039 |
| `constructive` | Linear C=0.25 | 600-item Opus audit | 0.765 | 0.690 | 0.823 | 0.712 | 0.038 |
| `topic` | Linear C=4.0 | 600-item Opus audit | 0.678 | 0.671 | 0.198 | 0.610 | 0.076 |
| `loaded` | MLP h=128 | BABE test (n=1,000) | 0.760 | 0.757 | 0.559 | 0.741 | 0.038 |
| `clickbait` | MLP h=256 | Clickbait test (n=3,206) | 0.978 | 0.978 | 0.508 | 0.974 | 0.005 |
| `lean` | Linear C=0.25 | Baly media split (n=1,300) | 0.485 | 0.481 | 0.461 | 0.515 | 0.113 |

### Teacher-to-teacher agreement (Sonnet vs Opus, n=600)
- `tone`: 88.0% agreement, Cohen's kappa 0.800
- `polarizing`: 94.0% agreement, Cohen's kappa 0.844
- `constructive`: 91.7% agreement, Cohen's kappa 0.732
- `topic`: 89.0% agreement, Cohen's kappa 0.875
- `intensity`: 77.2% exact agreement, weighted kappa 0.801

### Consensus subset (items where Sonnet and Opus agree)
- `tone`: acc 0.706, macro-F1 0.682
- `intensity`: acc 0.721, macro-F1 0.676
- `polarizing`: acc 0.894, macro-F1 0.863
- `constructive`: acc 0.796, macro-F1 0.718
- `topic`: acc 0.723, macro-F1 0.713

### Outlet-level lean aggregation (Baly unseen test outlets)
- All 29 test outlets: Spearman 0.333, macro-F1 0.303 (`band=0.02` tuned on validation outlets only)
- Test outlets with at least 5 articles (n=15): Spearman **0.515**, macro-F1 0.296

Single-headline unseen-outlet lean is deliberately reported honestly on the media split (never random split). Averaging across multiple articles per outlet substantially improves rank ordering.

### Backbone ablation (validation probe, frozen int8)
| Backbone | Size (bytes) | Mean val macro-F1 (5 teacher heads) |
|---|---:|---:|
| `all-MiniLM-L6-v2` | 22,972,370 (22.0 MB) | 0.7005 |
| `bge-small-en-v1.5` | 34,014,426 (32.4 MB) | 0.7172 |

`all-MiniLM-L6-v2` is retained as the default runtime backbone because it reduces browser download size by 32.5% while staying within 0.017 mean macro-F1 of `bge-small-en-v1.5`.

### Quantization parity (fp32 vs int8 ONNX, n=600 audit items)
- Mean embedding cosine similarity: **0.99126**
- Speedup (int8 vs fp32 on CPU): **1.40x**
- Label agreement per head: `tone` 94.3%, `intensity` 96.7%, `polarizing` 98.0%, `constructive` 97.2%, `topic` 94.5%, `lean` 91.7%, `loaded` 97.0%, `clickbait` 96.3%.

### CPU latency (i7-8700, 4 ORT threads, int8 ONNX)
- Batch size 1: median **6.64 ms**, p95 **13.17 ms**
- Batch size 32: median **12.30 ms/headline** (81.3 headlines/sec under shared server load)

### Transformer-free student (`pn2-student-b8192`, raw text)
| Head | Held-out F1 | Acc | Fidelity vs full model |
|---|---:|---:|---:|
| `clickbait` | 0.956 | 0.956 | 95.0% |
| `polarizing` | 0.745 | 0.802 | 82.0% |
| `loaded` | 0.723 | 0.726 | 76.0% |
| `constructive` | 0.613 | 0.740 | 72.5% |
| `tone` | 0.530 | 0.547 | 57.3% |
| `lean` | 0.454 | 0.469 | 42.9% |

## Limitations and ethical considerations
- Single-headline political lean is noisy and trails a strong lexical baseline (0.481 vs 0.515 macro-F1) on unseen outlets. UI always labels lean as an estimate and warns readers.
- English-only training data; US-centric news framing dominates Baly and HuffPost.
- Teacher labels reflect LLM judgment (audited across two model families, not yet validated against a large crowd of diverse human raters).
- Calm headline rewriting (`posinews/ml/calm.py`) is strictly rule-based and guarded by embedding cosine >= 0.80 and lower `loaded + clickbait` score; it never invents facts and preserves original headlines inline.

## Reproduce
```bash
. .venv/bin/activate
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.prepare --backbone all-MiniLM-L6-v2
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.train_supervised --backbone all-MiniLM-L6-v2
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.train_teacher --backbone all-MiniLM-L6-v2
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.ablation_full
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -m training.student
python -m engine.build
```
