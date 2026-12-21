# PosiNews v2: Competitive, Academic, and Licensing Research

Access date for all external sources and pricing checks: `2026-12-20`.
All third-party bias placements recorded in `posinews/outlets_reference.json` are published reference baselines and are kept strictly separate from PosiNews's model-measured lean (`measured_lean`).

## 1. Executive Summary

PosiNews v2 rebuilds Poyraz Bahcivan's 2024 research project (originally API-driven, see `Addressing News-Induced Anxiety`, Nov 2024, survey `n=97`) into a fully local, edge-capable news intelligence platform with zero runtime LLM dependency. Across the survey (`n=97`, 68% students, 47.4% aged 12-18, 5 continents), 56% of respondents reported feeling emotionally drained or overwhelmed after reading news, mean overwhelm was 6.49/10, 52.6% read news to stay informed, 50.5% followed political news, 46.4% consumed news daily (26.8% several times per week), and 45.4% accessed news on social media (19.6% apps, 18.6% websites).

This document maps 5 strong competitors (5 strengths each, 25 total) directly to the PosiNews v2 feature IDs in `SPEC.md`, surveys academic/open-source baselines, and documents licensing constraints that must be cleared before commercial launch.

---

## 2. Five Competitors, 25 Strengths, and Integration Mapping

### 2.1 Ground News (`G1-G5`)

- **Model & pricing (verified 2026-12-20):** Freemium consumer subscription aggregator. Free tier provides basic comparison and capped daily Blindspot access (6 stories/day). **Premium** is roughly \$3.33-\$3.99/month billed annually (~\$39.99/yr). **Vantage** is \$99.99/yr (~\$8.33/month, frequently discounted via creator sponsorships to ~\$59.99/yr).
  - Sources: [Ground News Subscribe](https://ground.news/subscribe), [Ground News Blindspot](https://ground.news/blindspot) (accessed `2026-12-20`).
- **Bias data basis:** Averages ratings from AllSides, Ad Fontes Media, and Media Bias/Fact Check (MBFC). In September 2025, Columbia Journalism Review reported licensing friction where AllSides stated Ground News used its ratings without formal permission or payment, whereas Ad Fontes confirmed a paid license ([CJR, "The Business of Balance", Sep 2025](https://www.cjr.org/analysis/the-business-of-balance-ground-news.php)).

| ID | Ground News strength | Why it succeeds | PosiNews v2 integration |
|---|---|---|---|
| G1 | Per-story coverage bar (L/C/R distribution) | Compresses multi-outlet framing into a single glanceable ratio before the reader clicks. Low cognitive load makes bias visible in under 2 seconds. | Story-level `coverage: {left, center, right}` computed from PosiNews's own model-measured lean in `posinews/export.py` and rendered on every story card and story page. |
| G2 | Blindspot feed (underreported by one side) | Turns omission (the hardest bias to notice) into a daily habit loop and gives subscribers a concrete reason to return. | Automated `blindspot: 'left' \| 'right' \| null` flag on story clusters and a dedicated Blindspot filter/section in the web edition. |
| G3 | Outlet ownership and funding transparency | Shifts skepticism from vague distrust toward verifiable structural incentives (conglomerates, state funding, nonprofits). | Verified ownership data and source URLs for all 39 outlets in `posinews/publishers.json`, displayed on every source profile page (including 2026 Skydance/WBD, Versant/CNBC, BuzzFeed/Allen, and GNN Group updates). |
| G4 | "My News Bias" reading-diet dashboard | Creates personal accountability and high retention by showing readers their own consumption skew rather than lecturing them. | "My reading diet" report computed 100% on device from local browser history (no server tracking, zero accounts required). |
| G5 | Browser extension bias overlay | Meets readers where they already consume news (social links, search results), turning off-platform reading into an acquisition funnel. | Manifest V3 extension (`extension/`) running local C99/WASM + quantized ONNX scoring on headlines across any webpage without sending browsing history to a server. |

### 2.2 AllSides (`A1-A5`)

- **Model & pricing (verified 2026-12-20):** Free public comparison portal funded by individual sustaining memberships, enterprise/API data licensing, Balance Certification audits, and bulk **AllSides for Schools** memberships (custom district quotes; individual educator discounts roughly 50% off consumer rates; COPPA/FERPA compliance notices for classroom logins).
  - Sources: [AllSides Rating Methods](https://www.allsides.com/media-bias/media-bias-rating-methods), [AllSides Schools](https://www.allsides.com/schools) (accessed `2026-12-20`).

| ID | AllSides strength | Why it succeeds | PosiNews v2 integration |
|---|---|---|---|
| A1 | Side-by-side 3-column headline comparison | Putting Left, Center, and Right headlines for one event side by side lets readers see word-choice divergence directly instead of trusting a label. | Story detail view displays grouped Left / Center / Right headlines side by side for every multi-source cluster. |
| A2 | Transparent multi-method rating methodology | Publishing rubrics, panels, and rating shifts builds institutional trust and defuses partisan accusations of black-box bias. | Public methodology page + `docs/MODEL_CARD.md` + `docs/DATASHEET.md` detailing splits, baselines, teacher agreement, and calibration (ECE). |
| A3 | Blind bias surveys (brand-blind rating) | Stripping logos removes brand priors so evaluation measures text rather than reputation. Also acts as a participatory engagement loop. | Interactive blind headline rating tool: users score tone and lean with outlet names hidden, compare with the model, and export JSON for the community dataset. |
| A4 | Daily balanced newsletter/digest | A finite, predictable morning email matches daily news habits (46.4% daily in Poyraz's survey) and protects reader retention without push spam. | `posinews/export.py` generates a daily balanced digest bundle (HTML email template + RSS + JSON) split into uplifting, solutions, and essential stories. |
| A5 | Schools & media-literacy curriculum | Educators are trusted institutional distributors with zero-CAC classroom adoption and recurring budget cycles. | Classroom mode with "spot the loaded word" media-literacy exercises and printable worksheets, privacy-safe by default (local-first, no student accounts required for core exercises). |

### 2.3 Ad Fontes Media (`F1-F5`)

- **Model & pricing (verified 2026-12-20):** Dual consumer/educator + value-based B2B data licensing model. Individual/educator web plans ("News Newbie" / "News Nerd") run roughly \$4.95-\$12.99/month. Commercial **IMBC Pro / Data Platform** tiers scale by organization size: Startup / Small Biz / Nonprofit ~\$250/month (\$3,000/yr, 1-3 seats), Mid-Market ~\$2,000/month (\$24,000/yr, up to 10 seats), Enterprise starting ~\$6,000/month (\$72,000/yr, up to 20 seats), plus ad-tech segments (The Trade Desk, PubMatic, Peer39, Barometer) and real-time JSON APIs.
  - Sources: [Ad Fontes B2B Data Products and Pricing](https://adfontesmedia.com/b2b-data-products-and-pricing/), [Interactive Media Bias Chart](https://app.adfontesmedia.com/chart/interactive) (accessed `2026-12-20`).
- **Note:** Poyraz's 2024 paper explicitly used the Ad Fontes chart to select reliable outlets for v1.

| ID | Ad Fontes strength | Why it succeeds | PosiNews v2 integration |
|---|---|---|---|
| F1 | Two-axis map (bias x reliability/expression) | Separating direction from quality/sensationalism prevents false equivalence between calm reporting and outrage commentary. | Interactive two-axis source map plotting model-measured lean vs. loaded-language / clickbait / sensationalism rate for all 39 outlets. |
| F2 | Article-level scoring (not outlet-only) | Legacy outlets mix straight news, wire copy, and opinion columns. Scoring every article captures variance that outlet tags erase. | Pipeline scores every individual RSS article across 8 heads before aggregating story and source statistics. |
| F3 | Published methodology and panel audits | White papers and rubric versioning make scores defensible to advertisers, universities, and regulators. | Published `docs/MODEL_CARD.md`, `docs/DATASHEET.md`, `reports/ablation.json`, `reports/teacher_agreement.json`, and held-out JSON eval artifacts. |
| F4 | B2B data API for brand suitability | Solves a quantifiable revenue problem: crude keyword blocking costs US news publishers roughly \$2.8B/yr by over-blocking benign stories (CHEQ / Univ. of Baltimore; see Section 5 of `GROWTH.md`). | FastAPI service (`posinews/api.py`) exposing `/v1/analyze`, `/v1/stories`, `/v1/sources`, and OpenAPI docs as a self-hosted / B2B tone-and-suitability demo. |
| F5 | Score explainability | Commercial and academic buyers reject unexplained scores; visible evidence builds confidence and exposes model errors early. | "Why this score" panel highlighting exact loaded terms from `loaded_lexicon.json`, per-head probability distributions, temperature-calibrated confidence, and uncertainty cues. |

### 2.4 Particle / Mina Labs (`P1-P5`)

- **Model & pricing (verified 2026-12-20):** Venture-backed mobile AI news aggregator (Mina Labs, founded by former Twitter engineers Sara Beykpour and Marcel Molina; \$10.9M Series A led by Lightspeed with Axel Springer). Free core app; **Particle+** subscription at \$2.99/month (\$29.99/yr) unlocks custom summary styles, voice selection, private AI Q&A, crossword archive, and icons.
  - Sources: [TechCrunch coverage of Particle](https://techcrunch.com/) (accessed `2026-12-20`), [Apple App Store listing](https://apps.apple.com/) (accessed `2026-12-20`).

| ID | Particle strength | Why it succeeds | PosiNews v2 integration |
|---|---|---|---|
| P1 | Multi-source story summaries | Saves readers from opening 8 redundant tabs covering the same breaking event while preserving cross-source nuance. | Local extractive multi-source story summary built deterministically from cluster articles (zero runtime LLM cost, zero hallucination risk). |
| P2 | "Opposite Sides" framing comparison | Shows how each side talks about the same story rather than merely counting how many articles each side wrote. | `framing: {left: [terms], right: [terms]}` lexical contrast per story cluster, rendered alongside article comparisons. |
| P3 | Selectable summary styles (ELI5, 5Ws) | Matches reading depth to the user's current time and cognitive load (quick commute scan vs. deeper brief). | Toggle between Brief, Key facts, and Full views on story pages using structured extractive outputs. |
| P4 | Audio playback / listen mode | Captures screen-free commuting and low-fatigue consumption, reducing doomscrolling posture and visual strain. | On-device Web Speech API audio edition so users can listen to the daily digest with zero cloud TTS cost or latency. |
| P5 | Publisher-first outbound attribution | Avoids hostile scraper optics and aligns incentives with newsrooms by giving clear credit and direct click-through traffic. | Every article and story item names its outlet clearly, shows ownership context, and links directly to the original publisher URL. |

### 2.5 Positive-News Segment: Good News Network, Nice News, Positive News UK (`N1-N5`)

- **Models & pricing (verified 2026-12-20):**
  - **Good News Network (GNN):** Founded 1997; acquired in October 2026 by **GNN Group** ([GNN About](https://www.goodnewsnetwork.org/more/about-us/)). Ad-supported web publisher plus voluntary reader memberships ranging from \$2 to \$500 (ad-free perks, ebooks, audio).
  - **Nice News:** Launched 2021; grew to roughly 820,000-1,000,000 daily newsletter subscribers within three years. Free to readers, funded by brand sponsorships and native newsletter ads (campaign budgets spanning under \$5k to over \$100k).
  - **Positive News (UK):** Structured as a reader-owned consumer co-operative. Digital subscription ~£20/yr; recurring supporter memberships typically £5-£10+/month; quarterly print edition worldwide (international shipping surcharge ~£20/yr); institutional licensing for schools and universities.
- **Poyraz's own research critique (2024 reflection):** Existing positive-news sites (specifically noting Upworthy, The Dodo, and Good News Network) often feel shallow, curated, and escapist, avoiding meaningful global or political events. Given that 50.5% of Poyraz's survey respondents primarily follow political news and 52.6% read to stay informed, pure feel-good curation fails the core user need. PosiNews answers this with a **constructive journalism lens** and **calm headline reframing** that still covers hard news seriously.

| ID | Positive-news strength | Why it succeeds | PosiNews v2 integration |
|---|---|---|---|
| N1 | Positive/uplifting default experience | Proves sustained mass demand for non-anxiety-inducing news entry points (Nice News ~820k-1M subs). | Mood dial (`uplifting` / `balanced` / `everything`) lets readers control emotional exposure while staying informed on major news. |
| N2 | Dedicated good-news categories | Helps anxious readers jump straight to lower-threat progress beats (science, environment, health, society). | Multi-class `topic` head (11 categories including `science_tech`, `health`, `environment`, `society`, `politics`, `world`, `business`, `culture`, `sports`, `lifestyle`, `crime_justice`). |
| N3 | Daily positive morning notification | Builds a healthy ritual anchor that replaces compulsive late-night doomscrolling (45.4% social media habit). | Local browser Notification API opt-in plus daily positive RSS feed; zero server push infrastructure required. |
| N4 | Solutions-journalism framing | Differentiates serious constructive journalism (Positive News UK, Reasons to be Cheerful, Fix The News) from fluff/animal-video escapism. | Dedicated `constructive` classification head trained to detect evidence-based responses and systemic progress, even inside hard-news beats. |
| N5 | Finite edition / low-anxiety pacing | Counteracts infinite-scroll reward loops (highlighted by Poyraz's doomscrolling literature review). | Daily finite edition bundle with an explicit "you are done for today" completion state at the end of the feed. |

---

## 3. Academic and Open-Source Landscape

### 3.1 Foundational NLP & News Analysis Systems

| Work / System | Core method | Strengths | Limitations vs. PosiNews v2 |
|---|---|---|---|
| **Baly et al. (2020)**, We Can Detect Your Bias (EMNLP 2020; [GitHub](https://github.com/ramybaly/Article-Bias-Prediction)) | Political ideology (left/center/right) classification on full news articles with adversarial media adaptation to prevent outlet fingerprinting. | Establishes the gold-standard **media-split** evaluation (unseen test outlets), exposing overfitting on random splits. | Heavy full-article transformer pipeline; no emotional-impact/intensity, constructive, or calm-reframing heads; research-only source labels. |
| **BABE / Spinde et al. (2021)**, Neural Media Bias Detection Using Distant Supervision With BABE (EMNLP 2021; [GitHub](https://github.com/Media-Bias-Group/Neural-Media-Bias-Detection-Using-Distant-Supervision-With-BABE)) | Expert-annotated sentence- and word-level linguistic bias (loaded language). | High-quality word-level annotations enable explainability (used to build PosiNews's 98-term `loaded_lexicon.json`). | Non-commercial license (CC BY-NC-SA 4.0); focuses on partisan/subjective wording without tone, intensity, or constructive framing. |
| **Chakraborty et al. (2016)**, Stop Clickbait (IEEE/ACM ASONAM 2016; [GitHub](https://github.com/bhargaviparanjape/clickbait)) | Supervised SVM clickbait classifier with linguistic features and browser extension prototype. | Fast, accurate headline clickbait detection; MIT-licensed codebase and benchmark. | Binary clickbait only; no emotional impact, political lean, or headline reframing. |
| **VADER (Hutto & Gilbert, 2014)**, ICWSM-14 | Rule-based sentiment lexicon (`-4` to `+4` valence) with negation, booster, and punctuation heuristics tuned for social media. | Zero training cost, fully local, interpretable, microsecond speed. | Measures **surface lexical polarity**, not **emotional impact** on the reader. In news, negative words can describe positive progress ("Cancer deaths drop sharply") and neutral-worded headlines can still induce acute anxiety. |
| **GDELT Tone / GCAM** ([gdeltproject.org](https://www.gdeltproject.org)) | Global event database scoring document tone via word dictionaries; GCAM incorporates the VADER lexicon strictly in bag-of-words mode (negation and intensifier rules disabled). | Massive global multilingual scale and historical time series. | Disables negation/order logic in GCAM VADER; coarse document-level dictionary ratios; no loaded-word highlight, clickbait, constructive, or bias-spectrum UI. |

### 3.2 Psychological Literature Grounding (from Poyraz's 2024 Paper)

PosiNews v2 inherits the psychological premise established in Poyraz Bahcivan's November 2024 paper (`Addressing News-Induced Anxiety`), citing:
- **Havrylets et al. (2018):** Negative TV news worsened mood across participants; 75% of elicited facial reactions were fear and anger, moderated by burnout severity.
- **Andersen, Djerf-Pierre, & Shehata (2024):** The Scary World Syndrome (Mass Communication and Society), linking negativity bias to societal anxiety cultivation.
- **Van der Meer & Hameleers (2022):** Confirmatory negativity bias in news selection (Digital Journalism); notably found that **informing readers about negativity bias helps counter it** (directly motivating PosiNews's explainability and reading-diet features).
- **McNaughton-Cassill (2001):** Media exposure predictive of trait anxiety at low optimism levels (Anxiety, Stress & Coping; cited as 2007 in the 2024 paper body, 2001 in its reference list).
- **Longpre et al. (2021):** Positive and neutral news did not modulate stress reactivity, memory, or affect compared to negative news (PLOS ONE), confirming people can stay informed without physiological stress costs.
- **Soroka (2006):** Asymmetric public responses to bad vs. good economic news (Journal of Politics).

### 3.3 Why PosiNews v2 Differs Technically

1. **Fully local, zero runtime LLM:** One shared quantized ONNX encoder pass feeds 8 lightweight classification heads (`tone`, `intensity`, `polarizing`, `constructive`, `topic`, `lean`, `loaded`, `clickbait`), plus a C99 `int8` engine compiled to native, WASM (`315,276` bytes), ARM Cortex-M4 (`309,940` bytes `.text`), and RISC-V (`310,276` bytes `.text`) with `62.7 us` median host latency (`reports/engine.json`).
2. **Emotional impact, not just polarity:** Explicitly models reader-impact `tone`, `intensity` (0-3), `polarizing`, and `constructive` separately from `loaded` language and `clickbait`.
3. **Constructive lens over escapism:** Keeps hard political and world news visible through a calm, solutions-aware filter rather than hiding behind feel-good trivia.
4. **Guarded calm headline reframing:** Optional offline batch rewriting that keeps original headlines visible and enforces numeric/entity preservation, cosine similarity thresholds, and measurable drops in loaded/clickbait probability.
5. **Independent lean measurement:** Avoids embedding third-party bias ratings inside runtime scoring, sidestepping the licensing trap described below.

---

## 4. Licensing and Legal Landscape

Before charging money, publishing trained weights commercially, or offering a paid B2B API, Poyraz must address the dataset and rating-IP constraints below.

| Asset / Dataset | License / Status | Commercial use allowed? | Action required before monetization |
|---|---|---|---|
| **AllSides ratings** | Proprietary IP. CJR (Sep 2025) reported AllSides objected to unlicensed commercial use by Ground News ([CJR](https://www.cjr.org/analysis/the-business-of-balance-ground-news.php)). | **No** without paid license. | Never scrape or redistribute AllSides scores in paid products. Keep `outlets_reference.json` strictly as attributed, non-commercial research comparison metadata, or drop/replace with paid license or own blind-rating data. |
| **Ad Fontes Media ratings** | Proprietary IP; commercial licenses start at ~\$3,000/yr (Startup/Nonprofit) up to \$72,000+/yr (Enterprise). | **No** without license. | Same separation rule: PosiNews's model computes its own `measured_lean` from article text; cite Ad Fontes only as historical source-selection reference (2024 paper). |
| **BABE dataset (Spinde et al., 2021)** | **CC BY-NC-SA 4.0** (Attribution-NonCommercial-ShareAlike). | **No** (NonCommercial + ShareAlike). | Do **not** ship `loaded` head weights or `loaded_lexicon.json` derived from BABE in a paid commercial product. Retrain on clean internally labeled or permissively licensed data. |
| **Baly et al. (2020) Article-Bias-Prediction** | Codebase: Apache-2.0. Underlying scraped news articles & AllSides-derived labels: **research data**. | **Unclear / Risky** for direct commercial redistribution or commercial training on AllSides labels. | Treat `lean` head trained on Baly as research/demo only. Retrain on own blind-survey labels (feature A3) + clean public metadata before commercial launch. |
| **HuffPost News Category Dataset (Misra)** | **CC BY 4.0** (Attribution 4.0 International). | **Yes**, with attribution. | Safe to retain with clear attribution (confirm underlying headline copyright/fair-use norms for any text redistribution; do not redistribute full article bodies). |
| **Clickbait dataset (`bhargaviparanjape/clickbait`)** | **MIT License** on GitHub repository (code + dataset). | **Yes** (repository MIT; confirm third-party headline source rights if redistributing raw CSV). | Safe for commercial model training; avoid bundling raw scraped headlines in commercial artifacts. |
| **Claude teacher labels (`teacher_sonnet.jsonl`, `teacher_opus_audit.jsonl`)** | Generated via vendor subscription for non-competing downstream classifier (`HANDOFF.md` note). | Verify current vendor commercial-use terms before launching paid B2B API. | Check current Anthropic terms of service specifically for distilled weights in a paid product; supplement with human/community gold set. |
| **Live RSS feeds (39 outlets)** | Publisher-owned copyright. | Indexing headlines + short metadata + outbound links (P5) is standard aggregator practice; **never** republish full article bodies. | Always link out prominently to the original publisher, honor `robots.txt` / RSS terms, respect takedown requests, and avoid bypassing paywalls. |

### Commercial Retraining Roadmap (Cleanroom Path)

1. **Freeze research demo (`v2.0`):** Clearly mark current BABE/Baly-trained `loaded` and `lean` heads as **non-commercial research / portfolio demo** in `docs/MODEL_CARD.md` and the web UI.
2. **Collect clean labels via A3 (Blind Rating Tool):** Gather multi-rater blind annotations on public headlines (tone, intensity, loaded wording, perceived lean) under an explicit CC0 / commercial-compatible contributor license.
3. **Train clean `v2.1` commercial heads:** Replace BABE with internal loaded-language annotations (plus active learning on uncertain predictions) and replace Baly/AllSides labels with either (a) PosiNews's own multi-rater lean rubric, or (b) a formal startup data license once revenue justifies \$3,000/yr+.
4. **School compliance review (A5):** Before selling district licenses, publish a plain-English COPPA/FERPA privacy statement highlighting PosiNews's core advantage: zero student accounts and local-only browser computation.
