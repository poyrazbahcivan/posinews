# PosiNews Local Headline Meter (Manifest V3 Extension)

Feature G5: scores news headlines on any page for emotional tone, loaded wording,
clickbait framing, constructive signal, and political lean estimate **fully on-device**
using the transformer-free PosiNews C99 student compiled to WebAssembly (`student.wasm`).

- Zero network requests and zero remote scripts.
- Strict MV3 CSP (`script-src 'self' 'wasm-unsafe-eval'`).
- Lightweight hashed n-gram student (~115 KB WASM, no transformer download).

## Setup (Developer Mode)
1. Build engine artifacts: `python -m engine.build`
2. Copy `engine/build/student.wasm` and `engine/build/student_manifest.json` into `extension/`.
3. Open `chrome://extensions`, enable Developer mode, click "Load unpacked", select `extension/`.

## Test
Run `node tests/test_extension.mjs` (Playwright headless Chromium with local fixture page on `127.0.0.1`).
