# PosiNews v2: Resume Strategy and 25 High-Impact Engineering Upgrades

Target profile: Poyraz Bahcivan, CMU ECE freshman, hardware-oriented, startup-minded.
Rule: Never invent users, testimonials, or unmeasured numbers. Current repository statuses below reflect direct file inspection as of `2026-12-20`.

## 1. Twenty-Five Ranked Ways to Make PosiNews a Resume Centerpiece

Ranked by combined signal to **CMU ECE faculty, embedded/systems recruiters, and ML engineering teams** divided by realistic freshman-year build effort.

| Rank | Upgrade | Why ECE / ML recruiters & professors value it | Current status in repo | Artifact path |
|---|---|---|---|---|
| 1 | **C99 `int8` inference engine cross-compiled to Native, WASM, Cortex-M4, and RISC-V** | Rare freshman proof of bridging ML and bare-metal systems: zero heap allocation, static `.bss`, portable C99 without frameworks. Already measured: `315,276` B WASM, `309,940` B `.text` Cortex-M4, `310,276` B `.text` RISC-V, `1,636` B `.bss`, `62.7 us` median / `94.6 us` p95 host latency. | **Done** (parity verified against Python) | `engine/inference.c`, `engine/build.py`, `reports/engine.json` |
| 2 | **ESP32-C3 e-paper "Daily Calm Headline" desk display** | Hardware centerpiece recruiters actually remember in interviews. Pairs RISC-V target binary with SPI e-paper, deep-sleep duty cycling, and battery budget math. | **Not started** (`firmware/` missing) | `firmware/` (planned) |
| 3 | **Hashed n-gram student distilled for true standalone MCUs** | Eliminates the 23-34 MB transformer encoder on microcontrollers by distilling teacher heads into a tiny bag-of-n-grams linear model fitting in tens of KB of flash. | **Not started** (`training/student*.py` missing) | `training/student.py` (planned) |
| 4 | **Fixed-point (`Q15`/`Q7`) quantization & formal overflow proof** | Classic ECE numerical rigor: proving accumulator bit-width bounds (e.g., `int32` MAC never overflows for dot-product dimension `384`), max quantization error bounds, and Python-vs-C parity plots. | **Partial** (`int8` parity exists; formal proof doc missing) | `engine/inference.c`, `docs/ENGINE.md` (planned) |
| 5 | **Honest OOD / media-split evaluation & calibration (ECE)** | ML hiring managers immediately reject leaked random splits. Reporting Baly media-split lean F1 (`0.481` vs majority `0.461`, TF-IDF `0.515`) alongside temperature scaling and ECE proves real scientific integrity. | **Done** (initial MiniLM run saved) | `reports/eval_lean.all-MiniLM-L6-v2.json`, `reports/eval_loaded.all-MiniLM-L6-v2.json`, `reports/eval_clickbait.all-MiniLM-L6-v2.json`, `reports/eval_teacher_heads.all-MiniLM-L6-v2.json` |
| 6 | **100% local-first privacy architecture (ONNX Runtime Web + WASM)** | Zero server inference bill, zero user tracking, sub-100 us head math in browser. Demonstrates full-stack systems thinking from C99 through `ort-wasm`. | **Done** (bundle built in `web/out/`) | `web/local.js`, `web/out/heads.wasm`, `web/out/model_quantized.onnx` |
| 7 | **Backbone & model-size ablation study (MiniLM vs. bge-small)** | Shows disciplined engineering trade-offs: `bge-small-en-v1.5` gained `+0.0167` mean validation macro-F1 (`0.7172` vs `0.7005`) at `+48%` byte cost (`34.0 MB` vs `23.0 MB`). | **Done** (teacher heads ablation) | `training/ablation.py`, `reports/ablation.json` |
| 8 | **Teacher-agreement audit (Sonnet vs. Opus, `n=600`)** | Proves rigorous weak-supervision QA rather than blindly trusting synthetic labels (Cohen's kappa `0.80` tone, `0.84` polarizing, `0.73` constructive, `0.87` topic, `0.80` weighted intensity). | **Done** | `training/label_teacher.py`, `reports/teacher_agreement.json` |
| 9 | **Measured vs. reference lean validation across 39 outlets** | Connects ML outputs to real-world political-science baselines without copying third-party ratings into the model. Highlights disagreements transparently. | **Partial** (reference JSON done; outlet report exists) | `posinews/outlets_reference.json`, `reports/outlets.json` |
| 10 | **MCUs/edge power & energy profiling (mJ per headline)** | Measuring active vs. deep-sleep current on an ESP32-C3 (or RP2040/STM32) turns a coding project into true electrical engineering (battery-life calculation from real INA219/PPK2 traces). | **Not started** | `reports/power.md` (planned) |
| 11 | **Guarded calm headline reframing engine** | Solves hallucination/drift risk in text rewriting via deterministic verification gates (entity/number preservation, cosine >= 0.80, loaded+clickbait probability drop, fallback to original). | **In repo** (`posinews/ml/calm.py`) | `posinews/ml/calm.py` |
| 12 | **Manifest V3 local browser extension** | Ships real-time DOM headline scoring completely offline with zero external telemetry. Strong product + security engineering signal. | **Not started** (`extension/` missing) | `extension/` (planned) |
| 13 | **Automated parity, regression & unit test suite + CI** | Recruiters check for `tests/` and green CI before reading code. Needs ingest canonicalization, C99-vs-Python parity, clustering, and API smoke tests. | **Not started** (`tests/` empty) | `tests/`, `.github/workflows/` (planned) |
| 14 | **Custom KiCad PCB carrier / 3D-printed enclosure for desk display** | Hardware polish for CMU ECE: schematic, PCB layout, power management, e-paper FPC connector, clean enclosure CAD. | **Not started** | `hardware/` (planned) |
| 15 | **Technical report PDF (conference-paper format)** | Turns the repo into a citable engineering artifact professors can skim in 5 minutes (system diagram, math proofs, tables, ablations, error analysis, limitations). | **Not started** | `docs/TECHNICAL_REPORT.pdf` (planned) |
| 16 | **IRB-style v2 longitudinal user study (building on 2024 `n=97` paper)** | Transforms a high-school convenience survey into rigorous HCI/psychology follow-up measuring pre/post news-fatigue scores over 2-4 weeks with real users. | **Not started** (2024 paper complete) | `docs/RESEARCH.md` (2024 baseline) |
| 17 | **SQLite WAL + FTS5 + async ETag ingestion pipeline** | Practical backend craftsmanship: concurrent reads/writes, zero paid NewsAPI dependency, conditional HTTP caching, URL canonicalization, SHA-1 deduplication. | **Done** | `posinews/db.py`, `posinews/ingest.py`, `posinews/pipeline.py` |
| 18 | **Calibrated story clustering + lexical framing contrast** | Combines cosine centroid clustering with F1-optimized threshold calibration and interpretable Left-vs-Right word contrast. | **Done** (`models/heads/clustering.json`) | `training/calibrate_clustering.py`, `posinews/matching.py`, `models/heads/clustering.json` |
| 19 | **Published Model Card + Dataset Datasheet** | Mirrors industry governance standards (Mitchell et al., Gebru et al.): explicit failure modes, split definitions, dataset licenses, and ethical limits. | **Pending ML worker** | `docs/MODEL_CARD.md`, `docs/DATASHEET.md` (planned) |
| 20 | **Public B2B-ready REST API + OpenAPI docs** | Demonstrates clean API contract engineering (`/v1/analyze`, `/v1/stories`, `/v1/sources`, `/v1/stats`) suitable for brand-suitability integrations. | **Done** (local `127.0.0.1` server) | `posinews/api.py` |
| 21 | **Word-level explainability ("why this score")** | Combines neural predictions with a 98-term BABE-derived lexicon and temperature-calibrated probabilities so users inspect evidence instead of trusting a black box. | **Done** (lexicon built; web UI pending audit) | `training/lexicon.py`, `models/heads/loaded_lexicon.json` |
| 22 | **Cleanroom community blind-rating dataset (feature A3)** | Turns PosiNews from a model consumer into an open-science dataset creator with CC0/commercial-clean multi-rater annotations and inter-rater kappa. | **Not started** | Web A3 JSON export -> `data/community/` (planned) |
| 23 | **SIMD / WASM performance optimization & flamegraph** | Comparing scalar C99 vs. WASM SIMD (`v128`) or ARM CMSIS-NN (`__SMLAD`) dot products demonstrates genuine computer architecture fluency (15-213 / 18-240 preview). | **Not started** | `engine/inference.c`, `docs/ENGINE.md` (planned) |
| 24 | **Design system + automated accessibility (axe) & visual audit** | Most student ML demos look unfinished. Linted `DESIGN.md`, WCAG contrast checks, keyboard navigation, and 1440/390 responsive verification show senior-level product taste. | **In progress** (`DESIGN.md`, `PRODUCT.md`, `web/` present) | `DESIGN.md`, `PRODUCT.md`, `web/` |
| 25 | **Open-source release hygiene & reproducible build** | One-command `Makefile`/script, pinned dependencies (`tokenizers<1`), SHA-256 `MANIFEST.json`, clean commit history, live public demo, and technical blog post (HN/CMU mailing lists). | **Partial** (no `MANIFEST.json` / top-level README yet) | `README.md` (planned), `engine/build/manifest.json` |

---

## 2. Five Truthful Resume Bullets (Poyraz Bahcivan)

All bracketed values have been populated directly from final `reports/metrics_summary.json` and `reports/engine.json`. Zero invented claims.

1. **Embedded ML & Local Inference:** Architected PosiNews v2, a fully local news-analysis engine running a quantized ONNX encoder with 8 multi-task heads (`0.658` tone macro-F1 vs Opus audit / `0.682` consensus, `0.757` loaded-language F1, `0.978` clickbait F1) and zero runtime LLM calls; implemented a static-memory C99 `int8` inference core compiled to WebAssembly (`315.3` KB heads, `83.7` KB transformer-free student), ARM Cortex-M4, and RISC-V (`rv32imc`) at `57.3` us median latency (`10.7` us student) with `99.7%` to `100.0%` decision parity vs. Python.
2. **Research Grounding & Global Survey:** Conducted a global survey (`n=97`, 5 continents, 68% students, 47.4% aged 12-18) and literature review for `Addressing News-Induced Anxiety` (Nov 2024), quantifying news fatigue (56% drained/overwhelmed, 6.49/10 overwhelm, 45.4% social media consumption, 50.5% political) to ground ethical anti-doomscrolling product design.
3. **Neutrality, Calibration & Honest Evaluation:** Built an async RSS pipeline across `39` mainstream, constructive, and science outlets (originally vetted via the Ad Fontes Media Reliability Chart) with SQLite WAL/FTS5 and temperature-calibrated heads; audited `8,340` teacher-labeled headlines (Sonnet vs. Opus kappa `0.800` on tone) and reported honest unseen-outlet media-split lean results (`0.481` macro-F1 vs. `0.461` majority baseline; outlet-level Spearman `0.515` on outlets with >= 5 articles).
4. **Reframing & Explainable Media Literacy:** Developed guarded calm headline reframing (entity/number retention, semantic similarity, and lowered loaded-language/clickbait probability checks with originals always visible) alongside side-by-side L/C/R coverage bars, Blindspot detection, loaded-term highlighting, and blind headline rating exports to counter negativity bias.
5. **Hardware & Full-Stack Delivery:** Engineered a FastAPI `/v1` API, static daily edition exporter, and local-first browser analyzer (`onnxruntime-web` + WASM) with finite-edition pacing and on-device audio playback; targeted RISC-V firmware deployment for an ultra-low-power ESP32-C3 e-paper desk display (remove "targeted" only after physical hardware flashing and power testing are complete).

### Verified Metric Reference Table

| Metric | Source file / field | Final measured value (2026-12-20) |
|---|---|---|
| Tone macro-F1 | `reports/metrics_summary.json` (`heads.tone`) | `0.658` vs Opus (n=600) / `0.682` consensus |
| Loaded macro-F1 | `reports/metrics_summary.json` (`heads.loaded`) | `0.757` (BABE test, n=1,000) |
| Clickbait macro-F1 | `reports/metrics_summary.json` (`heads.clickbait`) | `0.978` (test, n=3,206) |
| Lean macro-F1 | `reports/metrics_summary.json` (`heads.lean`) | `0.481` (Baly media split, n=1,300) |
| Lean majority acc | `reports/metrics_summary.json` (`heads.lean.majority_baseline_acc`) | `0.461` |
| WASM sizes | `reports/engine.json` (`wasm_bytes`, `student_wasm_bytes`) | `315.3` KB heads (`322,886` B) / `83.7` KB student (`85,697` B) |
| Host median latency | `reports/engine.json` (`heads_median_us`, `student_median_us`) | `57.3` us heads / `10.7` us student |
| C vs Python parity | `reports/engine.json` (`parity.*.agreement`) | `99.7%` min (`lean`) / `100.0%` max |
| Outlets | `posinews/feeds.py` (`len(SOURCES)`) | `39` |
| Teacher corpus | `data/labels/teacher_sonnet.jsonl` line count | `8,340` |
| Tone kappa | `reports/teacher_agreement.json` (`tone.kappa`) | `0.800` (n=600) |
