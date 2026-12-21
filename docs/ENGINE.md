# PosiNews v2 Embedded Inference Engine

Zero-allocation C99 inference library (`engine/`) providing two runtime paths across x86_64 hosts, WebAssembly browsers, ARM Cortex-M4 microcontrollers, and RISC-V (ESP32-C3 class) microcontrollers.

## Architecture
```
Path A: Embedding Heads (hosts, browser Analyzer, MCUs with external encoder)
  [384-d L2-norm float] -> dynamic int16 quant -> int8 x int16 matmul (int32 acc)
                        -> optional ReLU (MLP) -> per-head logits -> temperature softmax

Path B: Transformer-Free Student (ESP32-C3 firmware, MV3 browser extension)
  [raw UTF-8 <= 256 B] -> ASCII lower + word tokens -> FNV-1a signed hashing (B=8192)
                       -> unigrams (1.0) + bigrams (1.2) + char 3/4-grams (0.4)
                       -> sparse L2 norm -> per-row int8 dot product -> 10 logits
```

Both paths contain **zero `malloc` calls**. All weights sit in `const` `.rodata` (flash); all scratch buffers are statically allocated in `.bss`.

## Source layout
- `engine/include/posinews.h`: public C99 API (`pn_init`, `pn_input`, `pn_output`, `pn_run`, `pn_run_fixed`, `pn_student_init`, `pn_student_run`, `pn_student_output`).
- `engine/src/heads.c`: 8-head embedding classifier (`pn_layer_f32` and integer-kernel `pn_layer_q`).
- `engine/src/student.c`: raw-text FNV-1a feature hasher + sparse int8 linear classifier matching `training/student.py` byte-for-byte.
- `engine/src/cli.c`: standalone host benchmark executable (`pn-bench`).
- `engine/js/heads.js` and `engine/js/student.js`: ES module WASM loaders.
- `engine/build.py`: verifies `models/MANIFEST.json` SHA-256 digests, emits C headers, compiles every target (`gcc` + `ziglang cc`), runs parity checks (Python vs native C vs fixed-point C vs Node WASM), measures sizes and latencies, and writes `reports/engine.json`.

## Quantization math and int32 overflow proof
For each weight row `w` of dimension `n <= 384`:
- `scale[j] = max_i(|w[j,i]|) / 127.0`
- `q_w[j,i] = clip(round(w[j,i] / scale[j]), -127, 127)` (symmetric `int8_t`)

For each input vector `x` of dimension `n <= 384`:
- `step = max_i(|x[i]|) / 32767.0`
- `q_x[i] = clip(round(x[i] / step), -32767, 32767)` (`int16_t`)

Accumulation uses signed 32-bit integer (`int32_t`). Worst-case absolute accumulator bound:
`max |acc| <= 384  127  32767 = 1,598,022,144 < INT32_MAX (2,147,483,647)`

Headroom: **25.6%** below signed 32-bit overflow. Neither saturation nor 64-bit accumulators are required for any layer in this model.

## Measured footprint per target (`reports/engine.json`)
| Target | Module | `.text` + `.rodata` (bytes) | `.data` (bytes) | `.bss` (bytes) |
|---|---|---:|---:|---:|
| WASM (`wasm32-freestanding`) | `heads.wasm` | 322,886 (315.3 KB) | N/A | static |
| WASM (`wasm32-freestanding`) | `student.wasm` | 85,697 (83.7 KB) | N/A | static |
| ARM Cortex-M4 (`thumb-freestanding-eabi`) | `heads` | 310,916 (303.6 KB) | 0 | 3,940 (3.8 KB) |
| ARM Cortex-M4 (`thumb-freestanding-eabi`) | `student` | 83,192 (81.2 KB) | 0 | 43,948 (42.9 KB) |
| RISC-V ESP32-C3 (`rv32imc`) | `heads` | 311,472 (304.2 KB) | 0 | 3,940 (3.8 KB) |
| RISC-V ESP32-C3 (`rv32imc`) | `student` | 83,652 (81.7 KB) | 0 | 43,948 (42.9 KB) |

Note: `heads` covers the 8 classification heads only (not the 22 MB MiniLM encoder). `student` is completely self-contained and runs directly from raw headline strings in 81.7 KB flash and 42.9 KB static RAM on ESP32-C3.

## Measured parity and latency
- **Host ctypes median latency (batch=1):**
  - 8-head embedding engine (`pn_run`): **57.32 us** (p95: 62.00 us)
  - 8-head integer-kernel (`pn_run_fixed`): **57.40 us**
  - Transformer-free student (`pn_student_run`): **10.67 us** (p95: 14.90 us)
- **Standalone C CLI (`pn-bench`, zero Python overhead):** `heads_f32_us=44.51`, `heads_q_us=46.46`, `student_us=4.40`.
- **8-head parity (Python vs native C, n=600 audit items):**
  - Label agreement: `tone` 100.0%, `intensity` 100.0%, `polarizing` 100.0%, `loaded` 100.0%, `clickbait` 100.0%, `constructive` 99.83%, `topic` 99.83%, `lean` 99.67%.
  - Max absolute probability diff across all heads: **0.0086**.
- **8-head WASM parity (Node vs Python, n=100):** max abs probability diff **0.0071**.
- **Student parity:**
  - Python vs native C (n=200): max abs logit diff **0.000003** (mean **0.000000**).
  - Python vs WASM (n=100): max abs logit diff **0.000003** (mean **0.000000**).

## Honest hardware limitations
- Cortex-M4 and RISC-V binaries are cross-compiled and verified via `size` from `ziglang cc`.
- On-chip cycle counts and power draw have **not** been measured on physical hardware; no hardware cycle claims are made.
- Companion ESP-IDF firmware (`firmware/esp32c3-epaper/`) is written against ESP-IDF v5 APIs with a stub font table in `epd_2in9.c` and is not yet flashed on an ESP32-C3 board.

## Rebuild
```bash
. .venv/bin/activate
python -m engine.build
cp engine/build/student.wasm engine/build/student_manifest.json extension/
```
