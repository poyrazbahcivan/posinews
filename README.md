# PosiNews v2

Fully local news emotional-impact, framing, and perspective-balance platform rebuilt from Poyraz Bahcivan's 2024 research (Addressing News-Induced Anxiety, n=97 survey). Zero cloud LLM calls at runtime. Runs on CPU, directly inside the browser (ONNX + WebAssembly), inside a Manifest V3 browser extension, and cross-compiles to ARM Cortex-M4 and RISC-V (ESP32-C3).

## Architecture
```
39 RSS feeds -> async ETag ingest -> ONNX all-MiniLM-L6-v2 int8 (384-d)
             -> 8 calibrated heads (tone, intensity, polarizing, constructive, topic, lean, loaded, clickbait)
             -> SQLite (WAL + FTS5) -> guarded story clustering -> blindspot detection
             -> local extractive MMR summaries + log-odds framing diff
             -> static edition bundle (web/out/data/) + FastAPI (/v1/analyze, /v1/suitability)
             -> C99 engine (native, WASM, Cortex-M4, RISC-V rv32imc)
             -> transformer-free FNV-1a student (ESP32-C3 firmware + MV3 extension)
```

## Key measured results
- **Teacher agreement (Sonnet vs Opus, n=600):** Cohen's kappa 0.73 to 0.87 (`tone` 0.800, `polarizing` 0.844, `topic` 0.875).
- **Supervised heads (held-out):** `clickbait` macro-F1 **0.978** (ECE 0.005); `loaded` macro-F1 **0.757** (BABE test, ECE 0.038); `lean` macro-F1 **0.481** (Baly media split, unseen outlets; outlet Spearman **0.515** on outlets with >= 5 articles).
- **Teacher heads (600-item Opus audit):** `polarizing` F1 **0.832**, `constructive` **0.690**, `topic` **0.671**, `tone` **0.658**, `intensity` **0.601**.
- **Embedded C99 engine (`reports/engine.json`):**
  - 8-head embedding engine: **57.3 us** median (`pn-bench` 44.5 us), `heads.wasm` 315.3 KB, Cortex-M4 `.text` 303.6 KB, 99.67% to 100.0% label parity vs Python.
  - Transformer-free student (raw text, B=8192 FNV-1a): **10.7 us** median (`pn-bench` 4.4 us), `student.wasm` 83.7 KB, ESP32-C3 (`rv32imc`) `.text` 81.7 KB / `.bss` 42.9 KB, max logit diff **3e-6** vs Python.

Full metrics, baselines, ablations, and commercial-use licensing caveats live in [docs/MODEL_CARD.md](docs/MODEL_CARD.md), [docs/DATASHEET.md](docs/DATASHEET.md), and [docs/ENGINE.md](docs/ENGINE.md).

## 25 competitor features integrated
- **Ground News (`G1-G5`):** L/C/R coverage bars (`#edition`, `#story`), Blindspot radar (`#coverage`), 39-outlet ownership (`#sources`), on-device "My reading diet" (`#reading`), local MV3 browser extension (`extension/`).
- **AllSides (`A1-A5`):** Side-by-side left/center/right headlines (`#story`), transparent methodology (`#methods`), blind headline rating with JSON export (`#blind`), daily balanced digest in HTML/RSS/TXT (`#digest`), printable classroom worksheet (`#classroom`).
- **Ad Fontes (`F1-F5`):** Two-axis lean x loaded source map (`#sources`), article-level scoring, published model card + datasheet, brand-suitability B2B API (`POST /v1/suitability` + `/openapi.json`), "Why this score?" drawer with highlighted loaded terms and uncertainty entropy.
- **Particle (`P1-P5`):** Local extractive MMR multi-source summaries, opposite-sides framing vocabulary diff, Brief / Key facts / Full tabs, audio edition via `speechSynthesis`, publisher-first outbound links.
- **Positive-news segment (`N1-N5`):** Mood dial (`Uplifting` / `Balanced` / `Everything` / `Solutions`), topic filters, local Notification API + RSS 2.0, constructive/solutions lens, finite "You are caught up for today" end state.
- **v1 features preserved:** Guarded calm headline reframing (original always visible), on-device personalization, daily brief.

## Quickstart
```bash
# 1. Serve web app + /v1/* API locally (loopback only)
.venv/bin/uvicorn posinews.api:app --host 127.0.0.1 --port 8765

# 2. Rebuild frontend bundle & export static edition data
export PATH="$HOME/.local/node22/bin:$PATH"
npm run build
.venv/bin/python -m posinews.export

# 3. Run RSS fetch + ML scoring tick (optional --calm)
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 .venv/bin/python -m posinews.pipeline --calm

# 4. Run tests
.venv/bin/python -m pytest -q
node tests/browser.mjs
node tests/test_extension.mjs
```

## Documentation
- [docs/MODEL_CARD.md](docs/MODEL_CARD.md): metrics, baselines, ablations, licensing caveats
- [docs/DATASHEET.md](docs/DATASHEET.md): 8,340-headline teacher corpus datasheet
- [docs/ENGINE.md](docs/ENGINE.md): C99 quantization, int32 overflow proof, WASM/MCU memory maps
- [docs/RESEARCH.md](docs/RESEARCH.md): 5 competitors x 5 strengths, academic landscape, licensing
- [docs/RESUME.md](docs/RESUME.md): 25 ranked ECE resume upgrades + resume bullets
- [docs/GROWTH.md](docs/GROWTH.md): 20 ranked revenue/reach strategies + 90-day plan
- [docs/PosiNews_v2_Technical_Report.pdf](docs/PosiNews_v2_Technical_Report.pdf): visual technical report
- [ops/DEPLOY.md](ops/DEPLOY.md): sandboxed systemd deployment kit (NOT installed)

## Privacy and security
- No accounts, no tracking, no third-party runtime requests, no hardcoded API keys.
- Reading diet, blind ratings, bookmarks, and preferences live strictly in `localStorage`.
- `posinews/api.py` binds to `127.0.0.1`, enforces `TrustedHostMiddleware`, strict CSP headers, and never fetches user-supplied URLs.
- Deployment units in `ops/` are written for review only and not installed.
