<p align="center">
  <a href="https://posi.poyraz.us">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.png">
      <img alt="PosiNews: calm, balanced news, scored on your own device." src="docs/img/banner-light.png" width="100%">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://posi.poyraz.us"><b>Live site</b></a> ·
  <a href="docs/PosiNews_Technical_Report.pdf"><b>Technical report</b></a> ·
  <a href="docs/MODEL_CARD.md"><b>Model card</b></a> ·
  <a href="docs/ENGINE.md"><b>C99 engine</b></a> ·
  <a href="docs/DATASHEET.md"><b>Datasheet</b></a>
</p>

<p align="center">
  <a href="https://github.com/poyrazbahcivan/posinews/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/poyrazbahcivan/posinews/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/poyrazbahcivan/posinews/releases"><img alt="Release v2.0" src="https://img.shields.io/badge/release-v2.0-0f6a52"></a>
  <a href="LICENSE"><img alt="Licence: PolyForm Noncommercial" src="https://img.shields.io/badge/licence-PolyForm%20Noncommercial-0f6a52"></a>
  <img alt="Runtime: no cloud model" src="https://img.shields.io/badge/runtime-no%20cloud%20model-0f6a52">
</p>

PosiNews reads 39 news outlets every 30 minutes and scores each headline for emotional tone, intensity, polarizing and constructive framing, topic, loaded wording and clickbait. It groups coverage of the same event across outlets and measures each outlet's political lean from its own wording, with an uncertainty interval.

All inference is local: a multi-task transformer fine-tuned on a desktop CPU, a static-memory C99 int8 engine that compiles to WebAssembly, ARM Cortex-M4 and RISC-V, and an 84 KB distilled model for a browser extension and an e-paper desk display.

It grew out of my 2024 survey, Addressing News-Induced Anxiety (n=97, five continents): 56% of respondents said the news left them drained, and mean overwhelm was 6.49 out of 10.

<p align="center">
  <img alt="Scoring a headline in the browser with the full model" src="docs/img/analyze-demo.gif" width="88%">
  <br><sub>The full fine-tuned model scoring a headline inside the browser. Nothing leaves the device.</sub>
</p>

## Results

Measured on held-out data with the int8 model that ships. Every number is generated from [`reports/`](reports) into the [model card](docs/MODEL_CARD.md).

| Task | Result | Comparison |
|---|---|---|
| Emotional tone, 999 test headlines | **0.788** macro-F1 | 0.760 on a live 2026 hold-out newer than all training data |
| Polarizing / constructive / topic | **0.913 / 0.801 / 0.848** | two-teacher consensus labels |
| Loaded wording (BABE) | **0.822** macro-F1 | word-count baseline 0.742 |
| Same-event story matching | **0.743** F1 | 0.623 for embedding similarity alone |
| Outlet lean vs published placements | **0.63** Spearman, 26 outlets | release snapshot; the site recomputes it live |
| Label quality, Claude Sonnet vs Opus | **0.73 to 0.92** Cohen's kappa | 999 relabelled items |
| fp32 to int8 | 133 MB to **34 MB** | embedding cosine 0.995 |
| Latency | **6.5 ms** per headline, one CPU | C99 heads 38 µs, distilled model 3.9 µs |

## What it looks like

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/sides-dark.png"><img alt="Side-by-side headlines for one event, grouped by each outlet's measured lean" src="docs/img/sides-light.png" width="100%"></picture>
  <br><sub>One event, every outlet, grouped by each outlet's measured lean.</sub>
</p>

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/map-dark.png"><img alt="Outlets plotted by measured lean against their share of loaded wording" src="docs/img/map-light.png" width="100%"></picture>
  <br><sub>Direction versus temperature: calm reporting and outrage can lean the same way.</sub>
</p>

<details>
<summary><b>More: outlet intervals and the published results</b></summary>

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/forest-dark.png"><img alt="Measured lean of each outlet with 95% bootstrap intervals" src="docs/img/forest-light.png" width="100%"></picture>

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/results-dark.png"><img alt="Held-out results table from the methods page" src="docs/img/results-light.png" width="100%"></picture>

</details>

## How it works

```mermaid
flowchart LR
  A[39 RSS feeds] --> B[(SQLite<br>WAL + FTS5)]
  B --> C[bge-small<br>fine-tuned, int8 ONNX]
  C --> D[8 calibrated heads]
  D --> E[C99 int8 engine<br>WASM, Cortex-M4, RISC-V]
  B --> F[Frozen MiniLM]
  F --> G[Learned same-event<br>pair model]
  G --> H[Stories, blindspots,<br>multi-source summaries]
  D --> I[Outlet lean with<br>bootstrap intervals]
  D --> J[Web app, API, RSS]
  H --> J
  I --> J
  K[84 KB hashed student] --> L[MV3 extension,<br>ESP32-C3 e-paper]
```

## Engineering highlights

- **Multi-task fine-tuning on a CPU.** One bge-small encoder learns eight tasks at once in 2.3 hours on six cores. On the same audit items, tone F1 rose from 0.682 with frozen embeddings to 0.801.
- **Two encoders, on purpose.** Fine-tuning for tone made unrelated same-topic headlines look alike, and similarity-only story matching collapsed to 0.25 F1. Stories now use a frozen encoder plus a logistic pair model over similarity, shared names, shared words and time gap.
- **Honest calibration.** Story-matching pairs were sampled evenly across similarity bins, but only about 4.5% of real cross-outlet pairs are the same event. Importance weighting turned an inflated 0.86 F1 into the 0.743 reported here.
- **Lean per outlet, never per headline.** A single headline from an unseen outlet is placed no better than a word-count baseline (0.497 vs 0.515 F1), so PosiNews only rates outlets: a trimmed mean of log-odds over 30 days, a bootstrap interval, and a side only when the interval clears the panel median.
- **Proven integer arithmetic.** The C99 engine uses int8 weights, int16 activations and int32 accumulators, with a written bound of 384 × 127 × 32767 = 1,597,981,056 below INT32_MAX. The same source builds natively, for WebAssembly and for two microcontroller ISAs, and matches Python decisions on 99.8 to 100% of test items.
- **Per-channel quantization.** Per-tensor int8 kept only 0.971 cosine to fp32; per-channel weights keep 0.995 at a quarter of the size.

<details>
<summary><b>What did not work</b></summary>

- A party classifier trained on 96,048 senator tweets reached 0.692 F1 on held-out senators but ranked news outlets close to random. Politicians' language does not transfer to newsroom copy.
- Controlling outlet lean for the stories or topics an outlet covers lowered agreement with published placements (Spearman 0.55 and 0.49, against 0.59 for the plain method on the same data; [`reports/outlet_lean_controls.json`](reports/outlet_lean_controls.json)). The simpler method stays.
- Per-headline lean was removed from the interface, the analyzer and the extension once it failed to beat its baseline.

</details>

## Quick start

```bash
git clone https://github.com/poyrazbahcivan/posinews && cd posinews
make setup                                              # Python venv and JS dependencies
gh release download v2.0 -D models/encoders/pn-bge-ft   # int8 encoder (34 MB), or: make finetune
make tick                                               # fetch, score, cluster and export one edition
make serve                                              # http://127.0.0.1:8765
```

<details>
<summary><b>All make targets</b></summary>

| Target | What it does |
|---|---|
| `make test` | Python tests; `node tests/browser.mjs` and `node tests/test_extension.mjs` run the browser and extension checks |
| `make finetune` | multi-task fine-tune of bge-small (about 2.3 h on a 6-core CPU) |
| `make rebuild` | heads, story matcher, student, rescored database, SHA-256 manifest, C/WASM engine, web bundle, tests |
| `make web` | rebuild the static site |
| `make lint` | design-system lint |

Model weights are not committed. `models/MANIFEST.json` pins their SHA-256 digests.

</details>

<details>
<summary><b>Repository layout</b></summary>

```
posinews/     ingest, pipeline, clustering, summaries, API (FastAPI), export
training/     teacher labels, fine-tuning, heads, story matcher, outlet lean, student, reports
engine/       C99 int8 library, WASM / Cortex-M4 / RISC-V builds, parity checks
web/          static web app (vanilla JS, onnxruntime-web, heads and student in WASM)
extension/    Manifest V3 browser extension, fully offline
firmware/     ESP32-C3 e-paper desk display (ESP-IDF)
reports/      every measured number, as JSON
docs/         model card, datasheet, engine notes, technical report, research
```

</details>

## Privacy

No accounts, no trackers, no third-party requests at runtime. Reading history, ratings and preferences stay in the browser. The API binds to loopback behind a strict Content Security Policy and never fetches user-supplied URLs. Claude labelled the training data offline with every tool disabled, and feed text is always treated as data. See [SECURITY.md](SECURITY.md).

## Licence and citation

PosiNews is source-available, not open source: free for personal and noncommercial use under the [PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use, including running it as a service, needs a licence from the author; the name and logo are not licensed. The `loaded` and `lean` heads are trained on research datasets (BABE, CC BY-NC-SA 4.0; Baly et al.) and are for non-commercial use until retrained on commercially licensed labels; details in the [model card](docs/MODEL_CARD.md). To cite PosiNews, use "Cite this repository" in the sidebar, generated from [CITATION.cff](CITATION.cff).

<p align="center"><sub>Built by Poyraz Bahcivan.</sub></p>
