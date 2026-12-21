# PosiNews

**Live:** https://posi.poyraz.us

A calmer way to read the news, built on my 2024 research (*Addressing News-Induced Anxiety*, n=97: 56% of respondents said news left them drained, mean overwhelm 6.49/10).

PosiNews reads 39 outlets, scores every headline for emotional tone, intensity, polarizing and constructive framing, topic, loaded wording and clickbait. It groups coverage of the same event across outlets and measures each outlet's political lean from its own wording. Everything runs locally: a desktop CPU, the reader's browser through WebAssembly, a browser extension, or an ESP32-C3 microcontroller. No cloud model is called at runtime.

## What is inside

```
39 RSS feeds ── async ETag fetch ── SQLite (WAL + FTS5)
                    │
                    ├── bge-small, fine-tuned on 8 tasks at once, int8 ONNX (34 MB)
                    │       └── 8 calibrated heads ── C99 int8 engine ── WASM / Cortex-M4 / RISC-V
                    │
                    ├── frozen MiniLM + learned same-event pair model ── stories (average linkage)
                    │       └── blindspots, framing contrast, extractive multi-source summaries
                    │
                    ├── outlet lean: trimmed log-odds + bootstrap interval, panel-relative sides
                    │
                    └── FastAPI (/v1/*) + static edition bundle ── web app, RSS, daily digest
hashed n-gram student (84 KB WASM) ── MV3 browser extension, ESP32-C3 e-paper firmware
```

## Results on held-out data

Measured on the int8 model that ships. Full tables, baselines and failure cases are in [docs/MODEL_CARD.md](docs/MODEL_CARD.md), generated from `reports/` by `training/model_card.py`.

| What | Result |
|---|---|
| Emotional tone, 999 test headlines (Sonnet/Opus consensus) | macro-F1 **0.788**; 0.760 on a live 2026 hold-out newer than every training item |
| Polarizing / constructive / topic framing | macro-F1 **0.913 / 0.801 / 0.848** |
| Loaded wording (BABE test) and clickbait | **0.822** (word-count baseline 0.742) and **0.990** |
| Story matching, held-out pairs weighted to real data | F1 **0.743** vs 0.623 for embedding similarity alone |
| Outlet lean vs published AllSides / Ad Fontes / MBFC placements | Spearman **0.627** over 26 outlets; 11 of 13 called sides match the published direction |
| Label quality, Claude Sonnet vs Claude Opus | Cohen's kappa 0.73 to 0.92 |
| Speed | 6.5 ms per headline on one CPU; C99 heads 38 us after the encoder; hashed student 3.9 us from raw text |
| Quantization | fp32 to int8: 133 MB to 34 MB, embedding cosine 0.995 |

### Findings that shaped the design
- **Fine-tuning for tone breaks story grouping.** On the fine-tuned encoder, same-topic headlines from different events look alike: cosine matching collapsed to 0.25 F1. Stories therefore use a separate frozen encoder plus a learned pair model.
- **Evenly sampled calibration pairs overstate quality.** Only about 4.5% of real cross-outlet pairs are the same event. Unweighted F1 (0.87) looked great; importance weighting gives the honest 0.743.
- **One headline cannot be placed politically.** Per-headline lean on unseen outlets (0.497 F1) does not beat a word-count baseline, so PosiNews only reports lean per outlet, with an uncertainty interval.
- **Politicians' language does not transfer.** A senator-tweet party classifier (0.692 F1 on held-out senators) ranked news outlets almost at random. Dropped.
- **Per-channel quantization matters.** Per-tensor int8 kept only 0.971 cosine to fp32 and cost up to 14 points of label agreement on one head.

## The 25 integrated competitor strengths
| Competitor | Strengths taken |
|---|---|
| Ground News | per-story left/center/right coverage bar, blindspot radar, ownership for all 39 outlets, on-device reading-diet report, browser extension |
| AllSides | side-by-side headlines, published methodology, brand-blind headline rating, daily balanced digest (HTML, RSS, text), classroom worksheet |
| Ad Fontes | two-axis map (lean vs loaded wording), article-level scoring, model card + datasheet, brand-suitability API, "why this score" explanations |
| Particle | multi-source summaries, framing contrast between sides, Brief / Key facts / Full views, listen mode, publisher-first links |
| Positive-news apps | mood dial, good-news topics, opt-in daily notification + RSS, solutions lens, finite edition that ends |

Details and sources: [docs/RESEARCH.md](docs/RESEARCH.md).

## Run it
```bash
make setup        # venv + JS deps
make serve        # http://127.0.0.1:8765
make tick         # fetch, score, cluster, export
make test         # Python tests; also node tests/test_extension.mjs and node tests/browser.mjs
make finetune     # ~2.3 h on a 6-core CPU
make rebuild      # heads, matcher, student, rescored DB, manifest, C/WASM engine, web bundle, tests
```
Model weights are not committed: download them from the release into `models/encoders/pn-bge-ft/`, or run `make finetune`. `models/MANIFEST.json` pins their SHA-256.

## Documentation
- [docs/MODEL_CARD.md](docs/MODEL_CARD.md): every metric, baseline and limitation
- [docs/DATASHEET.md](docs/DATASHEET.md): the 15,205-item teacher corpus and 558 story pairs
- [docs/ENGINE.md](docs/ENGINE.md): C99 int8 engine, overflow proof, WASM and MCU memory maps
- [docs/RESEARCH.md](docs/RESEARCH.md): competitors, academic landscape, licensing
- [docs/RESUME.md](docs/RESUME.md) and [docs/GROWTH.md](docs/GROWTH.md): project positioning and go-to-market plan
- [docs/PosiNews_Technical_Report.pdf](docs/PosiNews_Technical_Report.pdf): technical report

## Privacy and security
- No accounts, trackers or third-party requests at runtime. Reading history, ratings and preferences stay in the browser's `localStorage`.
- The API binds to loopback, enforces trusted hosts and a strict Content Security Policy, and never fetches user-supplied URLs.
- Labelling calls to Claude ran offline during training with every tool disabled; feed text is treated as data.
- Licensing: BABE and Baly et al. are research datasets. Retrain `loaded` and `lean` on commercially licensed labels before charging for outputs.
