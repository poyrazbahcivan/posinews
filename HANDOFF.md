# PosiNews: current state (2026-12-21)

Single canonical copy: `/home/pyro/Projects/posinews/v2`. Codex's working copy was merged and retired.

## Shipped
- Encoder `pn-bge-ft`: bge-small fine-tuned on 8 tasks (CPU, 2.3 h), per-channel int8 ONNX in `models/encoders/pn-bge-ft/`.
- Heads, learned story matcher (`models/heads/clustering.json`), hashed student, C99/WASM engine, extension, web app.
- Every number lives in `reports/metrics_summary.json`; `docs/MODEL_CARD.md` and the technical report are generated from it.
- Live locally: user services `posinews-web.service` (127.0.0.1:8765) and `posinews-pipeline.timer` (every 30 min).

## Rebuild after any model change
`make rebuild` (or `ops/rebuild_models.sh <encoder> [embed|student|rescore|outlet|finalize]`), then
`python -m training.model_card` and `python docs/report/build_report.py`.
Delete `data/cache/emb/*<encoder>*` first if the encoder weights changed under the same name.

## Waiting on Poyraz
- Live at https://posi.poyraz.us (Cloudflare tunnel to 127.0.0.1:8765). Every rebuild that restarts posinews-web is public immediately.
- Pushing the repo: his call and his commands.
- Model weights are gitignored; attach `models/encoders/pn-bge-ft/model_quantized.onnx` to a GitHub release.
- Hardware: flash the ESP32-C3 e-paper firmware, then measure energy per headline.
- Before charging money: retrain `loaded` and `lean` on commercially licensed labels.
