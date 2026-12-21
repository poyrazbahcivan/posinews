# Datasheet: PosiNews Teacher Corpus (8,340 Headlines)

Structured following Gebru et al. (2021), Datasheets for Datasets.

## 1. Motivation
PosiNews v2 needed multi-label annotations for emotional impact (`uplifting`, `neutral`, `distressing`), emotional intensity (`0` to `3`), polarizing framing, constructive/solutions framing, and topic across contemporary English news headlines. No single public dataset covered all five axes simultaneously at headline+lead granularity.

## 2. Composition
- **Size:** 8,340 English news items (`data/labels/corpus.parquet`).
- **Source mix:**
  - 1,154 live RSS headlines collected across 39 outlets in `posinews/feeds.py` (December 2026).
  - 6,286 sampled headlines from HuffPost News Category Dataset (CC BY 4.0).
  - 900 sampled headlines from Article-Bias-Prediction (Baly et al., 2020).
- **Splits:**
  - `train`: 6,968 items (hash-split by UID).
  - `valid`: 772 items (hash-split by UID).
  - `test`: 600 items (`data/labels/audit_uids.csv`), held out strictly from training and validation, independently re-labeled by Claude Opus.
- **Fields per record:** `uid`, `src`, `title`, `summary`, `tone`, `intensity`, `polarizing`, `constructive`, `topic`.
- **No personal data:** Contains public news headlines and leads only. No author tracking, subscriber records, or private user content.

## 3. Collection and annotation process
- Labeling ran via `training/label_teacher.py` invoking Claude Sonnet with tools disabled (`--tools ""`) and strict JSON output schema.
- 600 stratified test items were independently re-labeled by Claude Opus (`data/labels/teacher_opus_audit.jsonl`).
- Inter-teacher agreement (`reports/teacher_agreement.json`):
  - `tone`: 88.0% (Cohen's kappa 0.8001)
  - `polarizing`: 94.0% (Cohen's kappa 0.8441)
  - `constructive`: 91.7% (Cohen's kappa 0.7315)
  - `topic`: 89.0% (Cohen's kappa 0.8749)
  - `intensity`: 77.2% exact (weighted kappa 0.8007)

## 4. Preprocessing and labeling caveats
- Texts are formatted identically to serving time (`"<title>. <lead>"` truncated to 96 tokens for MiniLM) to prevent train/serve skew.
- Teacher labels capture LLM interpretation of emotional tone and framing rather than physiological stress measurements or human surveys.
- Blind headline ratings collected locally on-device (`#blind`) can be exported as JSON by consenting readers to grow a future human-annotated evaluation set.

## 5. Distribution and licensing
- HuffPost headlines carry CC BY 4.0 attribution.
- Baly headlines are derived from public news articles used in academic research; review downstream terms before redistributing raw article text.
- Claude teacher labels are produced under terms permitting non-competing classification models; verify licensing before commercial dataset redistribution.

## 6. Maintenance
- Corpus files live in `data/labels/` (committed locally for reproducibility).
- Split definitions are deterministic via `training/prepare.py` (`teacher_table()`).
