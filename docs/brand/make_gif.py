"""Assemble docs/brand/frames/*.png into docs/img/analyze-demo.gif.

Frame files are named f<index>-<hold>.png; hold is the number of 80 ms ticks to show it.
  python docs/brand/make_gif.py
"""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "img" / "analyze-demo.gif"
TICK_MS = 80
WIDTH = 880

frames, durations = [], []
for f in sorted((HERE / "frames").glob("f*.png")):
    hold = int(f.stem.split("-")[1])
    im = Image.open(f).convert("RGB")
    im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    frames.append(im)
    durations.append(hold * TICK_MS)

# One shared palette from the richest frame keeps colours stable and the file small.
palette = frames[-1].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
q = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in frames]
q[0].save(OUT, save_all=True, append_images=q[1:], duration=durations, loop=0, optimize=True, disposal=1)
print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.2f} MB, {len(q)} frames)")
