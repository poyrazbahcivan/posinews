# PosiNews v2. Everything runs on a CPU; nothing calls a cloud model at runtime.
PY ?= .venv/bin/python
NODE ?= $(HOME)/.local/node22/bin/node
ENCODER ?= pn-bge-ft

.PHONY: setup data finetune rebuild test serve tick web lint

setup:            ## venv + JS deps
	python3 -m venv .venv && $(PY) -m pip install -r requirements.txt pytest && npm ci

data:             ## build training tables and embedding caches (datasets in data/raw)
	$(PY) -m training.prepare --backbone all-MiniLM-L6-v2

finetune:         ## multi-task fine-tune of the encoder (about 3 h on a 6-core CPU)
	OMP_NUM_THREADS=6 $(PY) -m training.finetune --base BAAI/bge-small-en-v1.5 --name $(ENCODER) --epochs 4 --threads 6

rebuild:          ## heads, clustering, student, rescored DB, manifest, C/WASM engine, export, web, tests
	ops/rebuild_models.sh $(ENCODER)

test:
	$(PY) -m pytest -q tests

serve:
	$(PY) -m uvicorn posinews.api:app --host 127.0.0.1 --port 8765

tick:             ## one fetch -> score -> cluster -> export cycle
	$(PY) -m posinews.pipeline --calm && $(PY) -m posinews.export

web:
	$(NODE) web/build.mjs

lint:
	designmd lint DESIGN.md
