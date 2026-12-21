# PosiNews ESP32-C3 + 2.9" E-Paper Desk Display

Companion hardware firmware that fetches a daily `edition.json` over local Wi-Fi,
runs the transformer-free C99 hashed n-gram student **directly on the ESP32-C3**,
displays the top uplifting, low-load headline on a 296x128 monochrome e-paper panel,
and enters 6-hour deep sleep.

## Verification status
- Inference kernel (`engine/src/student.c` + generated int8 weights) **cross-compiles cleanly**
  for `riscv32-freestanding` (`rv32imc`). Exact `.text`/`.data`/`.bss` sizes are recorded in `reports/engine.json`.
- Full ESP-IDF firmware (`main.c`, `epd_2in9.c`) has **not** been compiled with ESP-IDF or flashed
  onto physical hardware yet. The 3x5 font renderer in `epd_2in9.c` is a bring-up stub to replace
  with a bitmap font table (e.g. `u8g2` or a 5x7 PROGMEM array) before flashing.

## Build (when ESP-IDF v5.x is installed)
1. First build weights: `python -m engine.build`
2. Copy `main/config.example.h` to `main/secrets.h` (gitignored) and enter local Wi-Fi + LAN URL. Without it the build falls back to the example config.
3. Run `idf.py set-target esp32c3 && idf.py build flash monitor`.

## Security
- Never commit `main/secrets.h`.
- Use a LAN HTTP endpoint or pin the CA certificate before pointing at an HTTPS host.
