# Datasheet: PosiNews Teacher Corpus (15,205 headlines)

Structured following Gebru et al. (2021), *Datasheets for Datasets*.

## 1. Motivation
PosiNews needed labels for five properties of a news item at once: emotional tone (`uplifting`, `neutral`, `distressing`), emotional intensity (`0` to `3`), polarizing framing, constructive (solutions) framing, and topic (11 classes). No public dataset covers all five at headline-plus-lead granularity, so the corpus was labelled by a large language model (the "teacher") and audited by a second, stronger model.

## 2. Composition
- **Size:** 15,205 English news items (`data/labels/corpus.parquet`).
- **Source mix:**
  - 1,553 live RSS items from the outlets in `posinews/feeds.py` (December 2026).
  - 12,752 headlines sampled from the HuffPost News Category Dataset (CC BY 4.0), stratified by category.
  - 900 headlines from Article-Bias-Prediction (Baly et al., 2020).
- **Splits** (`training/prepare.py`, `teacher_table()`):
  - `train`: 12,790 items (hash split by uid).
  - `valid`: 1,416 items (hash split by uid).
  - `test`: 999 items, never used for training or model selection:
    - **Audit set**, 600 items (`data/labels/audit_uids.csv`), stratified across sources.
    - **Live 2026 hold-out**, 399 items (`data/labels/live_test_uids.csv`): the newest RSS items, all published after every training item. This is a temporal test of how the models hold up on news they could not have seen.
- **Fields:** `uid`, `src`, `title`, `summary`, then per teacher `tone`, `intensity`, `polarizing`, `constructive`, `topic`.
- **No personal data:** public headlines and leads only.

## 3. Collection and annotation
- Labels come from `training/label_teacher.py`, which calls Claude Sonnet headlessly with every tool disabled (`--tools ""`, `--strict-mcp-config`) and a strict JSON output schema. Item text is passed as data and the prompt tells the model to ignore instructions inside it.
- All 999 test items were relabelled independently by Claude Opus (`teacher_opus_audit.jsonl`, `teacher_opus_live_test.jsonl`).
- Agreement between the two teachers:

| Label | Audit set (n=600): agree / kappa | Live 2026 (n=399): agree / kappa |
|---|---|---|
| Tone | 88.0% / 0.800 | 90.7% / 0.848 |
| Polarizing | 94.0% / 0.844 | 96.2% / 0.915 |
| Constructive | 91.7% / 0.732 | 96.5% / 0.857 |
| Topic | 89.0% / 0.875 | 91.0% / 0.894 |
| Intensity | 77.2% exact / weighted kappa 0.801 | not relabelled |

- Students are scored against **consensus** items (where Sonnet and Opus agree) and, separately, against Opus alone. Both are reported in `reports/metrics_summary.json`.

## 4. Story-matching pairs
- 558 pairs of articles from different outlets (`data/labels/pairs.parquet`), sampled evenly across 13 similarity bins (0.30 to 0.95) and split alternately into dev and test halves.
- Labelled "same specific event or not" by Claude Sonnet (`pairs_teacher.jsonl`).
- Because sampling is even across bins, every reported metric is importance-weighted back to the real distribution of cross-outlet pairs published within 72 hours. In that distribution only about 4% of pairs are the same event.

## 5. Caveats
- Texts are formatted exactly as at serving time (`"<title>. <lead>"`) to avoid train/serve skew.
- Teacher labels capture a model's reading of tone and framing, not measured reader stress. The 2024 survey (n=97) motivates the product; it is not a label source.
- Readers can export blind ratings from `#blind` as JSON. That is the planned route to a human-labelled evaluation set.

## 6. Licensing
- HuffPost items: CC BY 4.0, attribution required.
- Baly et al. and BABE are research datasets; check their terms before commercial redistribution, and retrain on commercially licensed labels before charging for model outputs.
- Teacher labels are model outputs; verify the provider terms before redistributing the labelled corpus commercially.

## 7. Maintenance
- Files live in `data/labels/`; split logic is deterministic in `training/prepare.py`.
- `training/extend_corpus.py` adds new live items and HuffPost samples with fresh uids, and backs up the previous corpus first (`corpus.v1.parquet`).
