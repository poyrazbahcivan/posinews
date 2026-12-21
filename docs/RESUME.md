# PosiNews v2: Resume Strategy and 25 High-Impact Engineering Upgrades

Target profile: Poyraz Bahcivan, CMU ECE freshman, hardware-oriented, startup-minded.
Rule: Never invent users, testimonials, or unmeasured numbers. Statuses below reflect direct inspection of the repository and its reports on `2026-12-21`.

## 1. Twenty-Five Ranked Ways to Make PosiNews a Resume Centerpiece

Ranked by combined signal to **CMU ECE faculty, embedded/systems recruiters, and ML engineering teams** divided by realistic freshman-year build effort.

| Rank | Upgrade | Why it matters to ECE faculty and engineering recruiters | Status | Evidence |
|---|---|---|---|---|
| 1 | **C99 int8 inference engine for native, WASM, Cortex-M4 and RISC-V** | Bridges ML and bare-metal systems: no heap, static buffers, portable C99, no framework. | **Done** | `engine/`, `reports/engine.json`, `docs/ENGINE.md` |
| 2 | **ESP32-C3 e-paper "daily calm headline" display** | A physical artifact interviewers remember; RISC-V target, SPI e-paper, deep sleep. | **Firmware written, not flashed** | `firmware/esp32c3-epaper/` |
| 3 | **Transformer-free hashed student for microcontrollers** | Distils the heads into an 84 KB model that runs from raw text in 3.9 us. | **Done** | `training/student.py`, `engine/src/student.c` |
| 4 | **Fixed-point quantization with an int32 overflow proof** | Classic numerical rigor: proven accumulator bound with 25.6% headroom, C-vs-Python parity. | **Done** | `docs/ENGINE.md` |
| 5 | **Honest evaluation: unseen-outlet splits, a live temporal hold-out, calibration** | Random splits leak; PosiNews reports media-split lean, a 2026 hold-out newer than all training data, and ECE. | **Done** | `docs/MODEL_CARD.md` |
| 6 | **Local-first inference in the browser** | No server inference bill, no tracking; browser output matches Python within 0.03 probability. | **Done** | `web/src/local.js` |
| 7 | **Encoder ablation and multi-task fine-tuning on a CPU** | Measured trade-off (MiniLM vs bge-small), then 2.3 h CPU fine-tune on 8 tasks; tone F1 0.682 to 0.801 on the same audit items. | **Done** | `training/ablation.py`, `training/finetune.py` |
| 8 | **Two-teacher label audit** | Weak supervision checked by a second model: kappa 0.73 to 0.92 on 999 items. | **Done** | `reports/teacher_agreement*.json` |
| 9 | **Outlet lean validated against published placements** | Spearman 0.627 vs AllSides / Ad Fontes / MBFC consensus, used only for checking. | **Done** | `training/outlet_lean.py` |
| 10 | **Energy per headline on real hardware** | Turns code into electrical engineering: current traces, battery-life math. | Not started (needs the board) | `reports/power.md` (planned) |
| 11 | **Guarded calm-headline rewriting** | Rule-based, meaning-checked rewrites with the original always shown; no hallucination risk. | **Done** | `posinews/ml/calm.py` |
| 12 | **Manifest V3 browser extension** | Scores headlines on any page, fully offline; automated test confirms zero external requests. | **Done** | `extension/`, `tests/test_extension.mjs` |
| 13 | **Test suite and CI** | Unit tests for the measurement logic, parity and release consistency; GitHub Actions workflow. | **Done** (CI runs once the repo is on GitHub) | `tests/`, `.github/workflows/ci.yml` |
| 14 | **KiCad carrier board and enclosure** | Hardware polish: schematic, layout, power, e-paper connector. | Not started | `hardware/` (planned) |
| 15 | **Technical report PDF** | A five-minute read for professors: system, method, results, failures. | **Done** | `docs/PosiNews_Technical_Report.pdf` |
| 16 | **Follow-up user study building on the 2024 survey (n=97)** | Turns the survey into a pre/post HCI study with real readers. | Not started | `docs/RESEARCH.md` |
| 17 | **SQLite WAL + FTS5 + async ETag pipeline** | Practical backend craft: conditional HTTP, canonical URLs, dedup, migrations. | **Done** | `posinews/db.py`, `posinews/ingest.py` |
| 18 | **Learned story matching** | Weighted calibration on 558 Claude-labelled pairs; learned pair model F1 0.743 vs 0.623 for similarity alone. | **Done** | `training/calibrate_clustering.py`, `posinews/matching.py` |
| 19 | **Model card and datasheet, generated from reports** | Industry governance practice; the card cannot drift from the numbers. | **Done** | `training/model_card.py`, `docs/DATASHEET.md` |
| 20 | **REST API with OpenAPI** | Clean contract for brand-suitability and research clients. | **Done** (local) | `posinews/api.py`, `/openapi.json` |
| 21 | **Explainability** | Per-head probabilities, uncertainty, highlighted loaded terms. | **Done** | `web/src/views/story.js` |
| 22 | **Open blind-rating dataset** | Community labels with agreement statistics. | **Partial**: export exists, no data collected yet | `#blind` |
| 23 | **SIMD kernels and flame graph** | Architecture fluency. Deprioritised: the encoder, already SIMD in ONNX Runtime, dominates cost; heads take 38 us. | Not started | |
| 24 | **Design system, accessibility and visual audit** | Linted DESIGN.md (0 errors), axe WCAG AA clean in light and dark, 1440/390 px screenshot audit. | **Done** | `DESIGN.md` |
| 25 | **Release hygiene and reproducible build** | Makefile, pinned deps, SHA-256 model manifest, one-command rebuild. | **Done locally**; public repo and demo need Poyraz's push and deploy | `Makefile`, `ops/rebuild_models.sh`, `models/MANIFEST.json` |

---

## 2. Five truthful resume bullets

Every number comes from `reports/metrics_summary.json`, `reports/engine.json` or the 2024 paper.

1. **Built PosiNews, a fully local news-analysis system** that fine-tunes a transformer encoder on 8 tasks on a desktop CPU and ships it as a 34 MB int8 model (per-channel quantization, 0.995 fidelity to fp32): emotional tone macro-F1 0.788 on 999 held-out headlines (0.760 on a live 2026 hold-out), loaded-language F1 0.822, clickbait 0.990, with zero cloud calls at runtime.
2. **Wrote a static-memory C99 int8 inference engine** for WebAssembly, ARM Cortex-M4 and RISC-V (ESP32-C3) with a proven int32 overflow bound; 38 us per headline for the heads and 3.9 us for an 84 KB transformer-free student, with 99.8 to 100% decision parity against Python.
3. **Designed honest evaluation:** two-model label audit (kappa 0.73 to 0.92), unseen-outlet and temporal hold-outs, importance-weighted calibration that exposed a 0.87 to 0.74 overstatement in story matching, and a learned same-event matcher beating embedding similarity by 0.12 F1.
4. **Measured political lean per outlet, not per headline**, with bootstrap intervals; rankings correlate 0.63 (Spearman) with published AllSides / Ad Fontes / MBFC placements, and documented negative results (per-headline lean, senator-tweet transfer).
5. **Grounded the product in my survey research** (n=97 across 5 continents; 56% drained by news, 6.49/10 overwhelm) and shipped a web app, browser extension and API integrating 25 competitor features, WCAG AA clean.

### Verified metric reference
| Metric | Source | Value (2026-12-21) |
|---|---|---|
| Tone macro-F1 (consensus, n=999 test) | `metrics_summary.json` `heads.tone.macro_f1` | 0.788 (live 2026: 0.760) |
| Polarizing / constructive / topic | `heads.*.macro_f1` | 0.913 / 0.801 / 0.848 |
| Loaded / clickbait | `heads.loaded`, `heads.clickbait` | 0.822 / 0.990 |
| Per-headline lean (unseen outlets) | `heads.lean` | 0.497 (word-count baseline 0.515) |
| Outlet lean vs published placements | `outlet_lean.live_outlets_vs_reference` | Spearman 0.627, 26 outlets |
| Story matching F1 (weighted, held out) | `clustering.test.f1` | 0.743 (similarity alone 0.623) |
| int8 fidelity | `fp32_vs_int8_parity.embedding_cosine_mean` | 0.995 |
| CPU latency per headline | `latency.batch_1.median_ms` | 6.5 ms |
| C99 heads / student | `engine.json` | 38 us / 3.9 us |
| Teacher corpus | `teacher_corpus.n_labelled` | 15,205 |
| Outlets | `posinews/feeds.py` | 39 |
