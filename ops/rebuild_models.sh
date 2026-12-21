#!/usr/bin/env bash
# Rebuild every model-dependent artifact for one encoder, in dependency order.
#   ops/rebuild_models.sh <encoder-name>     e.g. pn-minilm-ft
# The encoder must exist in models/encoders/<name>/ (training/finetune.py) or
# models/backbones/<name>/. Pauses the pipeline timer while heads change.
set -euo pipefail
cd "$(dirname "$0")/.."
B="${1:?encoder name}"
FROM="${2:-embed}"   # resume at: embed|student|rescore|outlet|finalize
run_from() { case "$FROM" in embed) return 0;; student) [[ "$1" != embed ]];; rescore) [[ "$1" =~ ^(rescore|outlet|finalize)$ ]];; outlet) [[ "$1" =~ ^(outlet|finalize)$ ]];; finalize) [[ "$1" == finalize ]];; esac; }
PY=.venv/bin/python
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-6}" OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-6}"
NODE="${NODE:-$HOME/.local/node22/bin/node}"
log() { printf '\n== %s  %s\n' "$(date +%H:%M:%S)" "$*"; }

systemctl --user stop posinews-pipeline.timer 2>/dev/null || true
trap 'systemctl --user start posinews-pipeline.timer 2>/dev/null || true' EXIT

run_from embed && { log "embed tables";            $PY -W ignore -m training.prepare --backbone "$B"
log "supervised heads";        $PY -W ignore -m training.train_supervised --backbone "$B"; }
run_from embed && { log "teacher heads";           $PY -W ignore -m training.train_teacher --backbone "$B"; }
run_from embed && { log "story clustering";        $PY -W ignore -m training.calibrate_clustering fit --backbone all-MiniLM-L6-v2  # frozen event encoder, see pipeline.match_embed
}
run_from student && { log "hashed student"; $PY -W ignore -m training.student; }

if run_from rescore; then
log "rescore database"
NEW=data/reader.rebuild.db
rm -f "$NEW" "$NEW"-wal "$NEW"-shm
$PY -W ignore -m training.reindex data/reader.db "$NEW"
STAMP=$(date +%Y%m%d-%H%M%S)
$PY -c "import sqlite3; sqlite3.connect('data/reader.db').execute('PRAGMA wal_checkpoint(TRUNCATE)')"
mv data/reader.db "data/reader.$STAMP.bak.db"
rm -f data/reader.db-wal data/reader.db-shm
mv "$NEW" data/reader.db
fi

run_from outlet && { log "outlet lean validation";  $PY -W ignore -m training.outlet_lean --backbone "$B"; }
log "metrics + manifest";      $PY -W ignore -m training.finalize
$PY -W ignore -m training.model_card
log "C99 / WASM / MCU engine"; $PY -W ignore -m engine.build
cp engine/build/student.wasm engine/build/student_manifest.json extension/
log "static export";           $PY -W ignore -m posinews.export
log "web bundle";              "$NODE" web/build.mjs
systemctl --user restart posinews-web.service 2>/dev/null || true
log "tests";                   $PY -m pytest -q tests
log "done ($B)"
