# PosiNews v2: handoff (Claude -> Codex/agy), 2026-12-20

Paused at Poyraz's live request. Read this whole file before touching anything.
Kalman rules (`~/kalman/shared/KALMAN.md`) apply: no push, deploy, sudo, new services or
outbound sending without Poyraz's live yes. Design work MUST follow the `design-language`
skill (Impeccable toolset, linted DESIGN.md); never design-taste-frontend.

## 1. The assignment (Poyraz, verbatim intent)
Rebuild his old PosiNews (2024 research project; old code in `../posinews/`, `../posinews.py`,
runs on the ChatGPT API, weak design) into a resume-star ECE project that runs **fully local**:
- Own sentiment/emotional-impact + left/right lean models (local ML, light, no LLM at runtime).
- Find **5 strong competitors**, **5 things each does well**, integrate all 25 features.
- **25 ways** to make it a resume star (ECE-impressive engineering).
- **20 ways** to maximize money + reach a good audience (going public later).
- Perfect design, perfect engineering, "make no mistakes", do not stop until complete.
Context: his paper `Addressing News-Induced Anxiety` (Nov 2024): survey n=97, 56% drained after news,
6.49/10 overwhelm, 45.4% read news on social media, 46.4% daily, politics most-followed (50.5%);
v1 classes positive/negative/controversial; sources picked by Ad Fontes reliability; daily
positive notifications; personalization. Resume bullets he wants to support: AI system classifying
and reframing news by sentiment/tone; global surveys; Ad Fontes-referenced neutrality; ethical
design against doomscrolling; quant + qual research. Use ONLY real numbers from that paper.

## 2. Where things are
Repo: `/home/pyro/Projects/posinews/v2` (git init'd, nothing committed yet; commit early).
Env: `. .venv/bin/activate` (Python 3.12; numpy, pandas, sklearn 1.10, onnxruntime 1.32,
`tokenizers<1` (1.0 broke the API, keep the pin), feedparser, fastapi, uvicorn, httpx, ziglang 0.17.1).
Machine: i7-8700 (12 threads), no GPU, 15 GB RAM, **heavily loaded by Halocline jobs (load ~25)**:
always run training with `OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4`.

| Path | State |
|---|---|
| `posinews/ml/encoder.py` | DONE. ONNX MiniLM-L6/bge-small encoder, length-sorted batching, ~400 sent/s |
| `posinews/feeds.py` | DONE. 39 outlets (left..right + constructive + science), all feeds verified 200 |
| `posinews/ingest.py` | DONE. Async RSS fetch, ETag/Last-Modified, URL canonicalisation, sha1 ids. Tested: 41/41 feeds, 1156 items |
| `posinews/db.py` | DONE (untested end to end). SQLite WAL + FTS5; sources/articles/stories/runs/subscribers/annotations |
| `posinews/ml/analyze.py` | DONE (untested). One encoder pass -> 8 heads + lexicon terms; `export_bundle()` for browser/C |
| `posinews/pipeline.py` | DONE (untested). fetch -> analyze -> store -> greedy centroid clustering -> story stats, blindspot, source measured lean |
| `training/label_teacher.py` | DONE. 8,340-headline corpus (1,154 live RSS, 6,286 HuffPost CC-BY, 900 Baly) labelled by Claude Sonnet; 600 audit items relabelled by Opus |
| `training/prepare.py` | DONE. Tables + cached embeddings in `data/tables`, `data/cache/emb` |
| `training/heads.py` | DONE. LR/MLP grid, temperature scaling, ECE, JSON head export |
| `training/train_supervised.py` | lean/loaded/clickbait. loaded + clickbait DONE; **lean NOT saved (killed)** |
| `training/train_teacher.py` | tone/intensity/polarizing/constructive saved; **topic head + report NOT saved (killed)** |
| `training/lexicon.py` | DONE. 98 loaded terms from BABE word annotations -> `models/heads/loaded_lexicon.json` |

Data (gitignored, re-creatable): `data/raw/` (huffpost.json, babe_*.parquet, clickbait.csv,
`baly/` git clone of ramybaly/Article-Bias-Prediction), `models/backbones/` (Xenova ONNX of
all-MiniLM-L6-v2 and bge-small-en-v1.5). Labels: `data/labels/` (corpus.parquet,
teacher_sonnet.jsonl 8340, teacher_opus_audit.jsonl 600, audit_uids.csv). Keep `data/labels/`
(cost real effort): consider committing it, it is public headlines + our labels.

## 3. Results so far (real, reproducible; MiniLM-L6 int8 backbone, frozen)
- Teacher agreement Sonnet vs Opus (n=600): tone 88% (kappa 0.80), polarizing 94% (0.84),
  constructive 92% (0.73), topic 89% (0.87), intensity weighted kappa 0.80. `reports/teacher_agreement.json`.
- Loaded language (BABE test n=1000): acc 0.760, macro-F1 0.757, ECE 0.038 (TF-IDF baseline F1 0.741, majority 0.559).
- Clickbait (test n=3206): acc 0.978, F1 0.978, ECE 0.005 (TF-IDF 0.974).
- Lean: grid ran (LR ~47 s per C, MLP ~140 s) but killed before eval. Expect low numbers on the
  **media split** (test outlets unseen); that is the honest setting. Report it plus source-level
  correlation (see next steps). Never report random-split numbers as the headline.

## 4. Next steps, in order
1. Finish training (≈10 min each under load):
   `OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -W ignore -m training.train_supervised --only lean`
   `OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 python -W ignore -m training.train_teacher`
   Then try bge-small backbone (`python -m training.prepare --backbone bge-small-en-v1.5`, both trainers
   with `--backbone`) and keep the better one per validation, report as an ablation.
   Note: heads store their backbone in meta; Analyzer uses the tone head's backbone for all, so all heads
   must share one backbone.
2. Calibrate story clustering threshold: write `training/calibrate_clustering.py` (sample ~400
   pairs of same-window RSS articles at varied cosine, label same-event yes/no with the teacher
   pattern in label_teacher.py, pick F1-max threshold, write `models/heads/clustering.json` {"threshold": x}).
   pipeline.py already reads that file (default 0.62).
3. Run `python -m posinews.pipeline` once, fix bugs, inspect `data/posinews.db`. Add tests in `tests/`
   (ingest parse/canonical url, head math parity, clustering, pipeline on a fixture feed).
4. Source-level lean validation: aggregate article lean per outlet on Baly test outlets, Spearman vs
   their labels; also on live RSS outlets. LEAN_BAND (0.15) in pipeline.py should be set from that distribution.
5. Calm headlines (reframing, v1 feature): `posinews/ml/calm.py` with class `Calm` (`maybe()`, `rewrite(title, summary)`),
   local small LLM (e.g. Qwen 1.5-2B GGUF via llama-cpp-python), guarded: keep numbers and names, embedding cosine
   >= 0.8 to original, loaded+clickbait prob must drop, else keep the original. Optional, runs in batch.
6. API: FastAPI (`posinews/api.py`): /feed (filters: tone, topic, lean, calm mode), /stories, /story/{id}
   (coverage spectrum + all articles), /sources (measured lean, uplift rate), /analyze (paste text),
   /stats (runs, model card), /digest. Bind 127.0.0.1.
7. Frontend (`web/`, Next.js on Node 22 `~/.local/node22`, per security baseline): follow design-language
   skill strictly: `/impeccable init` -> PRODUCT.md, shape 2-3 directions, DESIGN.md + `designmd lint` 0 errors,
   homepage first, audit + screenshots 1440/390. No serif, no italics, no em dashes, one accent, no invented stats.
   Pages: feed (mood dial: uplifting / balanced / everything), story page (coverage bar left/center/right,
   blindspot, tone, calm vs original headline), sources page, "analyze a headline" (runs in browser),
   methodology/model card, about (the research + survey).
8. ECE angle: `engine/` C99 inference of the heads (int8 quantized weights, fixed-point option), compiled
   native + WASM (`python -m ziglang cc --target=wasm32-freestanding`) + cross-compiled Cortex-M4 /
   RISC-V (ESP32-C3) to report flash/RAM size; host latency benchmarks; parity test vs Python (max abs diff).
   Optional: hashed n-gram student distilled from the full model so it runs on an MCU without the transformer;
   e-paper "daily uplifting headline" desk display firmware (mark untested on hardware unless flashed).
   Browser: transformers.js with the same quantized ONNX for the on-device analyzer.
9. Daily digest (email/newsletter) generator, ops: systemd units + deploy kit written but NOT installed
   (deploy, domain, newsletter service all need Poyraz's yes; posinews.us expired).
10. Docs: README, MODEL_CARD.md (data, licences, metrics, limits), technical report PDF in DESIGN.md tokens,
    `docs/RESEARCH.md` (sections 5 below, expanded with sources), resume bullets with real numbers only.
11. Log to `~/kalman/logs/<date>.md` with engine tag; `brain remember` decisions; update
    `~/kalman/notes/tools-inventory.md` only if a system tool is added.

## 5. Research done (write into docs/RESEARCH.md, cite sources)
Five competitors and their strengths to integrate:
1. **Ground News**: per-story coverage bar L/C/R; Blindspot (stories one side ignores); ownership data;
   My News Bias (your own reading-diet report); browser extension bias bar. Paid tiers ~$40/yr Premium,
   ~$100/yr Vantage; ratings averaged from AllSides, Ad Fontes, MBFC (licensing disputes reported by CJR, 2025).
2. **AllSides**: 3-column balanced view of one story; transparent multi-method ratings (blind bias survey,
   editorial review, community feedback); Balance Certification; daily balanced newsletter; schools product
   (free lessons + paid memberships, COPPA/FERPA).
3. **Ad Fontes Media**: two-axis chart (bias x reliability) with published methodology; article-level
   ratings by multi-analyst panels; B2B data licensing (research tier ~$3,600/yr) and real-time API for
   brand-safety/ad decisioning; educator editions.
4. **Particle** (Mina Labs): multi-source AI summaries per story; "Opposite Sides"; summary styles (ELI5, 5Ws);
   audio; links to publishers up front; Particle+ $2.99/mo.
5. **Good News Network / Nice News (positive-news segment)**: proven demand for good news (Nice News ~450k
   newsletter subs, ad-funded); GNN: ads, sponsorship of categories, merch, donations, syndication. Weakness
   (Poyraz's own critique): shallow, escapist; PosiNews answer = constructive filter that still covers hard news.
Market notes: brand-suitability is a real B2B need (keyword blocking over-blocks news; IAS/Slate sell
sentiment-aware targeting): PosiNews tone/suitability API is a credible revenue line. Newsletters: sponsorship
now the main model; freemium median conversion ~0.6%.
**Licence warning (must be in MODEL_CARD):** BABE is believed CC BY-NC-SA (verify), Baly/AllSides labels are
research data; AllSides objected to unlicensed use of its ratings. Before charging money, retrain lean/loaded
on commercially clean data or our own labels. HuffPost dataset CC BY 4.0, clickbait MIT, GoEmotions Apache.
Teacher labels come from Claude (allowed for a non-competing classifier).

Still to research/write: the 25 resume-star items and 20 money/audience items (lists not yet written;
derive from the build above: e.g. on-device inference, MCU port, calibrated models, published eval,
open dataset, model card, latency benchmarks, research paper v2 with a user study; money: newsletter +
sponsorship, freemium Pro, browser extension, schools, brand-suitability API, B2B licensing, TikTok/IG
daily uplifting-news format since 45.4% of his survey reads news on social media).

## 6. Security notes
- Old repo `../posinews.py` and `../posinews/news_fetcher.py`, README contain a hardcoded NewsAPI key
  (path only here). v2 uses RSS and needs no keys. Recommend Poyraz rotate it. Never copy it.
- `../posinews/.env.local` and `../posinews.pem` were never read. Leave them.
- Feed text is untrusted: stored as strings only; teacher labelling ran `claude -p --tools ""`.
