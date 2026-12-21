"""Build docs/PosiNews_Technical_Report.pdf from the released reports.

Renders an HTML report (Public Sans, PosiNews design tokens, inline SVG charts)
and prints it to PDF with headless Chromium via docs/report/print.mjs.

  python docs/report/build_report.py
"""
from __future__ import annotations

import html
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from posinews.feeds import SOURCES  # noqa: E402

R = ROOT / "reports"
OUT_HTML = ROOT / "docs" / "report" / "report.html"
OUT_PDF = ROOT / "docs" / "PosiNews_Technical_Report.pdf"
FONT = ROOT / "node_modules/@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2"
NAMES = {s.id: s.name for s in SOURCES}
ACC, INK, MUTED, LINE, SURF, LEFT, RIGHT = "#0f6a52", "#141816", "#4a544e", "#c9d1ca", "#edf0ec", "#3d5a80", "#a6523c"


def j(n):
    return json.loads((R / n).read_text())


def f3(v):
    return "n/a" if v is None else f"{v:.3f}"


def bars(rows, maxv=1.0, w=330, label_w=118, unit=""):
    """Horizontal bar chart. rows: (label, value, secondary value or None)."""
    h = 26 * len(rows) + 10
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" role="img">']
    span = w - label_w - 46
    for i, (lab, v, b) in enumerate(rows):
        y = 8 + 26 * i
        out.append(f'<text x="0" y="{y + 13}" class="t">{html.escape(lab)}</text>')
        out.append(f'<rect x="{label_w}" y="{y + 2}" width="{span}" height="14" fill="{SURF}"/>')
        if b is not None:
            out.append(f'<rect x="{label_w}" y="{y + 6}" width="{span * b / maxv:.1f}" height="6" fill="{LINE}"/>')
        out.append(f'<rect x="{label_w}" y="{y + 2}" width="{span * v / maxv:.1f}" height="14" fill="{ACC}" opacity="0.9"/>')
        out.append(f'<text x="{label_w + span + 8}" y="{y + 13}" class="n">{v:.3f}{unit}</text>')
    out.append("</svg>")
    return "".join(out)


def forest(live):
    pts = [o for o in live if o["n"] >= 20 and o.get("side") in ("left", "center", "right")]
    pts.sort(key=lambda o: o["raw"])
    lo = min(o["lo"] for o in pts)
    hi = max(o["hi"] for o in pts)
    w, lw, h = 330, 112, 13 * len(pts) + 24
    med = sorted(o["raw"] for o in pts)[len(pts) // 2]
    x = lambda v: lw + (v - lo) / (hi - lo) * (w - lw - 44)  # noqa: E731
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" role="img">',
           f'<line x1="{x(med):.1f}" y1="0" x2="{x(med):.1f}" y2="{h - 18}" stroke="{LINE}" stroke-dasharray="3 3"/>']
    col = {"left": LEFT, "right": RIGHT, "center": ACC}
    for i, o in enumerate(pts):
        y = 10 + 13 * i
        out.append(f'<text x="0" y="{y + 3}" class="t s">{html.escape(NAMES.get(o["outlet"], o["outlet"]))}</text>')
        out.append(f'<line x1="{x(o["lo"]):.1f}" y1="{y}" x2="{x(o["hi"]):.1f}" y2="{y}" stroke="{MUTED}" stroke-width="1"/>')
        out.append(f'<circle cx="{x(o["raw"]):.1f}" cy="{y}" r="3.6" fill="{col[o["side"]]}"/>')
        out.append(f'<text x="{w - 38}" y="{y + 3}" class="t s">{o["side"]}</text>')
    out.append(f'<text x="{lw}" y="{h - 4}" class="t s">more left-coded</text>'
               f'<text x="{w - 44}" y="{h - 4}" class="t s" text-anchor="end">more right-coded</text></svg>')
    return "".join(out)


def diagram():
    top = ["39 RSS feeds", "SQLite WAL + FTS5", "bge-small, fine-tuned", "8 calibrated heads", "C99 engine, WASM, MCU"]
    bot = ["Frozen MiniLM", "Learned pair model", "Stories and blindspots", "Outlet lean, intervals"]
    bw, gap = 124, 18
    out = ['<svg viewBox="0 0 700 118" width="700" role="img">']
    for i, t in enumerate(top):
        x = i * (bw + gap)
        out.append(f'<rect x="{x}" y="4" width="{bw}" height="34" rx="6" fill="{SURF}" stroke="{LINE}"/>'
                   f'<text x="{x + bw / 2}" y="25" class="t" text-anchor="middle">{t}</text>')
        if i < len(top) - 1:
            out.append(f'<line x1="{x + bw}" y1="21" x2="{x + bw + gap}" y2="21" stroke="{MUTED}"/>')
    for i, t in enumerate(bot):
        x = (i + 1) * (bw + gap)
        out.append(f'<rect x="{x}" y="78" width="{bw}" height="34" rx="6" fill="#ffffff" stroke="{ACC}"/>'
                   f'<text x="{x + bw / 2}" y="99" class="t" text-anchor="middle">{t}</text>')
        if i < len(bot) - 1:
            out.append(f'<line x1="{x + bw}" y1="95" x2="{x + bw + gap}" y2="95" stroke="{ACC}"/>')
    out.append(f'<line x1="{1.5 * bw + gap}" y1="38" x2="{1.5 * bw + gap}" y2="78" stroke="{ACC}"/>')
    out.append("</svg>")
    return "".join(out)


def main():
    s, e, st = j("metrics_summary.json"), j("engine.json"), j("eval_student.json")
    ol, cl, H = j("outlet_lean.json"), s["clustering"], s["heads"]
    par, lat, enc = s["fp32_vs_int8_parity"], s["latency"], s["encoder"]
    ta, tl = s["teacher_agreement_audit"], s["teacher_agreement_live"]
    lv = ol["live_outlets_vs_reference"]
    head_rows = "".join(
        f"<tr><td>{k}</td><td>{html.escape(h['split'].split(' (')[0] if k in ('tone', 'intensity', 'polarizing', 'constructive', 'topic') else h['split'])}</td>"
        f"<td class=n>{f3(h['macro_f1'])}</td><td class=n>{f3(h.get('live_consensus_macro_f1'))}</td>"
        f"<td class=n>{f3(h.get('tfidf_baseline_macro_f1'))}</td><td class=n>{f3(h['ece'])}</td></tr>" for k, h in H.items())
    agree_rows = "".join(
        f"<tr><td>{k}</td><td class=n>{ta[k]['kappa']:.3f}</td><td class=n>{tl[k]['kappa']:.3f}</td></tr>"
        for k in ("tone", "polarizing", "constructive", "topic"))
    stu_rows = "".join(f"<tr><td>{k}</td><td class=n>{f3(h['vs_ground_truth']['macro_f1'])}</td>"
                       f"<td class=n>{100 * h['fidelity_vs_full_model']:.1f}%</td><td class=n>{h['int8_weight_bytes'] // 1024} KB</td></tr>"
                       for k, h in st["heads"].items())
    t = e["targets"]
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>PosiNews technical report</title><style>
@font-face {{ font-family: "Public Sans"; src: url("file://{FONT}") format("woff2"); font-weight: 100 900; }}
@page {{ size: Letter; margin: 16mm 16mm 18mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Public Sans", sans-serif; color: {INK}; font-size: 9.6pt; line-height: 1.5; margin: 0; }}
h1 {{ font-size: 25pt; line-height: 1.08; letter-spacing: -0.03em; margin: 0 0 6px; font-weight: 800; }}
h2 {{ font-size: 13pt; margin: 18px 0 6px; letter-spacing: -0.01em; font-weight: 750; break-after: avoid; }}
h3 {{ font-size: 10.5pt; margin: 12px 0 4px; font-weight: 700; break-after: avoid; }}
p {{ margin: 0 0 7px; }}
.sub {{ color: {MUTED}; font-size: 10.5pt; margin-bottom: 14px; }}
.rule {{ border-top: 2px solid {INK}; margin: 10px 0 14px; }}
.grid {{ break-inside: avoid; display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 10px 0 6px; }}
.kpi {{ border-top: 1px solid {LINE}; padding-top: 6px; }}
.kpi b {{ display: block; font-size: 17pt; color: {ACC}; letter-spacing: -0.02em; }}
.kpi span {{ color: {MUTED}; font-size: 8.4pt; }}
table {{ width: 100%; border-collapse: collapse; font-size: 8.6pt; margin: 4px 0 8px; break-inside: avoid; }}
th {{ text-align: left; border-bottom: 1px solid {INK}; padding: 3px 4px; font-weight: 700; }}
td {{ border-bottom: 1px solid {LINE}; padding: 3px 4px; vertical-align: top; }}
td.n, th.n {{ text-align: right; font-variant-numeric: tabular-nums; }}
svg .t {{ font: 600 9.5px "Public Sans", sans-serif; fill: {INK}; }}
svg .s {{ font-size: 8.5px; font-weight: 500; }}
svg .n {{ font: 600 9px "Public Sans", sans-serif; fill: {MUTED}; }}
.note {{ color: {MUTED}; font-size: 8.4pt; }}
.box {{ background: {SURF}; padding: 8px 10px; border-radius: 6px; margin: 6px 0 10px; break-inside: avoid; }}
ul {{ margin: 0 0 8px; padding-left: 16px; }} li {{ margin: 2px 0; }}
.pb {{ break-before: page; }}
</style></head><body>
<h1>PosiNews: local, honest measurement of news tone, framing and outlet lean</h1>
<div class="sub">Poyraz Bahcivan · Technical report · December 2026 · model {s['model_version']}</div>
<div class="rule"></div>
<p><b>Summary.</b> My 2024 survey (n=97, five continents) found that 56% of respondents felt drained by the news and rated overwhelm 6.49 out of 10. PosiNews rebuilds that project's ChatGPT prototype as a fully local system. A bge-small encoder fine-tuned on eight tasks on a desktop CPU, then quantized to int8, scores every headline from 39 outlets for emotional tone, intensity, polarizing and constructive framing, topic, loaded wording and clickbait. A separate frozen encoder and a learned pair model group coverage of the same event; political lean is measured per outlet with bootstrap intervals and validated against published placements. Inference runs on a CPU, in the browser via WebAssembly, and in a static-memory C99 engine cross-compiled for Cortex-M4 and RISC-V.</p>
<div class="kpis">
<div class="kpi"><b>{H['tone']['macro_f1']:.3f}</b><span>tone macro-F1, 999 held-out headlines</span></div>
<div class="kpi"><b>{cl['test']['f1']:.3f}</b><span>story-matching F1, weighted held-out pairs</span></div>
<div class="kpi"><b>{lv['spearman']:.2f}</b><span>outlet lean vs published placements (Spearman)</span></div>
<div class="kpi"><b>{lat['batch_1']['median_ms']:.1f} ms</b><span>per headline on one CPU, int8</span></div>
</div>

<h2>1. System</h2>
{diagram()}
<p class="note">Top: the scoring path shared by server, browser and microcontroller. Bottom: the measurement path that groups stories and places outlets.</p>
<div class="grid">
<div>
<h2>2. Data and labels</h2>
<p>No public dataset labels tone, intensity, polarizing, constructive framing and topic together, so 15,205 items (live RSS, HuffPost, Baly et al.) were labelled by Claude Sonnet with all tools disabled. All 999 test items were relabelled by Claude Opus. The test set combines a 600-item audit set with a 399-item <b>live 2026 hold-out</b> of the newest headlines, published after every training item.</p>
</div><div>
<h2>&nbsp;</h2>
<table><tr><th>Label</th><th class=n>kappa, audit</th><th class=n>kappa, live 2026</th></tr>{agree_rows}</table>
<p class="note">Students are scored on consensus items (both teachers agree) and against Opus alone. Loaded wording uses BABE, clickbait the Chakraborty corpus, lean the Baly et al. media split with unseen outlets.</p>
</div>
</div>

<h2>3. Results on held-out data</h2>
<table><tr><th>Head</th><th>Test set</th><th class=n>Macro-F1</th><th class=n>Live 2026</th><th class=n>Word-count baseline</th><th class=n>ECE</th></tr>{head_rows}</table>
<div class="grid">
<div><h3>Fine-tuning versus frozen encoders (tone, audit set)</h3>
{bars([("Frozen MiniLM", 0.682, None), ("Fine-tuned bge, int8", H['tone']['audit_consensus_macro_f1'], None)])}
<p class="note">Multi-task fine-tuning ran {enc['train_seconds'] / 3600:.1f} h on a 6-core CPU, 4 epochs, epoch chosen on validation only.</p></div>
<div><h3>Quantization: fp32 vs int8 embedding cosine</h3>
{bars([("Per-tensor int8", 0.971, None), ("Per-channel int8", par['embedding_cosine_mean'], None)], maxv=1.0)}
<p class="note">133 MB to 34 MB. Per-channel weights raised per-head label agreement with fp32 to {100 * par['min_label_agreement']:.1f}% at worst.</p></div>
</div>

<h2>4. Story matching</h2>
<p>558 cross-outlet pairs were sampled evenly across similarity bins and labelled "same specific event or not". Even sampling inflates metrics, because in real data only {100 * cl['test_positive_rate_weighted']:.1f}% of pairs within 72 hours are the same event. Every score below is importance-weighted back to that distribution and measured on the held-out half.</p>
<div class="grid"><div>
{bars([("Learned pair model", cl['test']['f1'], None), ("Similarity only", cl['baselines']['cosine']['test']['f1'], None), ("Similarity + anchors", cl['baselines']['cosine+anchor']['test']['f1'], None)])}
</div><div class="box"><b>Finding.</b> On the fine-tuned classification encoder, similarity-only matching fell to 0.25 F1: training for tone and topic pulls unrelated same-topic headlines together, and the first live run merged 26 outlets into one "story". Grouping now uses a frozen MiniLM and a logistic model over similarity, shared words, shared names and time gap, with average linkage over story members. Unweighted F1 was {cl['test_unweighted']['f1']:.2f}; the honest weighted figure is {cl['test']['f1']:.3f}.</div></div>

<h2>5. Outlet lean</h2>
<div class="grid"><div>
<p>A single headline cannot be placed politically: on unseen outlets the lean head scores {H['lean']['macro_f1']:.3f} macro-F1 against {H['lean']['tfidf_baseline_macro_f1']:.3f} for a word-count baseline. PosiNews therefore never labels a headline. For each outlet it takes a 10%-trimmed mean of log P(right) minus log P(left) over 30 days, with a 95% bootstrap interval, and assigns a side only with at least 20 articles and an interval that clears the panel median.</p>
<ul><li>Unseen Baly test outlets: Spearman {ol['baly_test_outlets']['spearman']:.3f} (n={ol['baly_test_outlets']['n_outlets']}).</li>
<li>Live panel vs published consensus (AllSides, Ad Fontes, MBFC; never used to fit): Spearman <b>{lv['spearman']:.3f}</b> over {lv['n_outlets']} outlets; {lv['sides_called']} sides called, {100 * lv['called_side_matches_reference_direction']:.0f}% in the published direction.</li>
<li>Negative result: a party classifier trained on 96,048 senator tweets (0.692 F1 on held-out senators) did not transfer to outlets.</li></ul>
</div><div>{forest(ol['live_outlets'])}</div></div>

<h2>6. Embedded engine</h2>
<div class="grid"><div>
<p>The heads are exported to a C99 library with no heap allocation: symmetric int8 weights, int16 activations and int32 accumulation, with a proven bound of 384 x 127 x 32767 = 1,597,981,056 below INT32_MAX (25.6% headroom). The same source builds natively, to WebAssembly, and for Cortex-M4 and RISC-V rv32imc.</p>
<table><tr><th>Target</th><th class=n>Heads .text</th><th class=n>Student .text</th><th class=n>Student .bss</th></tr>
<tr><td>WebAssembly</td><td class=n>{e['wasm_bytes'] / 1024:.0f} KB</td><td class=n>{e['student_wasm_bytes'] / 1024:.0f} KB</td><td class=n>static</td></tr>
<tr><td>Cortex-M4</td><td class=n>{t['cortex_m4']['heads']['text'] / 1024:.0f} KB</td><td class=n>{t['cortex_m4']['student']['text'] / 1024:.0f} KB</td><td class=n>{t['cortex_m4']['student']['bss'] / 1024:.0f} KB</td></tr>
<tr><td>RISC-V (ESP32-C3)</td><td class=n>{t['riscv32_rv32imc']['heads']['text'] / 1024:.0f} KB</td><td class=n>{t['riscv32_rv32imc']['student']['text'] / 1024:.0f} KB</td><td class=n>{t['riscv32_rv32imc']['student']['bss'] / 1024:.0f} KB</td></tr></table>
<p class="note">Heads: {e['heads_median_us']} us median after the encoder; student: {e['student_median_us']} us from raw text. C matches Python decisions on {100 * min(v['agreement'] for v in e['parity'].values()):.1f}% to 100% of 999 items. Not yet measured on physical boards.</p>
</div><div>
<h3>Transformer-free student</h3>
<p>For microcontrollers and the browser extension, word and character n-grams are hashed with FNV-1a into 8,192 buckets and fed to int8 linear heads. The hashing is bit-identical in Python and C.</p>
<table><tr><th>Head</th><th class=n>Test F1</th><th class=n>Agrees with full model</th><th class=n>Weights</th></tr>{stu_rows}</table>
</div></div>

<h2>7. Product</h2>
<p>The web app integrates 25 strengths from five competitors (Ground News, AllSides, Ad Fontes, Particle and positive-news apps): coverage bars and blindspots, side-by-side headlines, a two-axis outlet map, multi-source summaries, a mood dial and a finite daily edition. A Manifest V3 extension scores headlines on any page offline. Reading history stays in the browser. The interface passes automated WCAG 2 AA checks (axe) in light and dark themes.</p>

<h2>8. Limitations</h2>
<ul>
<li>Labels are one model's judgment audited by a second, not a large human panel; the 2024 survey motivates the product but is not a label source.</li>
<li>BABE and Baly et al. are research datasets: the loaded-wording and lean heads must be retrained on commercially licensed labels before any paid use.</li>
<li>Outlet lean measures wording, not accuracy, and shifts with the news cycle.</li>
<li>English and US-centric. Microcontroller builds are cross-compiled and size-verified but not yet profiled on hardware.</li>
</ul>
<p class="note">Code, data cards and every number in this report: the PosiNews repository (reports/*.json, docs/MODEL_CARD.md). Report generated by docs/report/build_report.py.</p>
</body></html>"""
    OUT_HTML.write_text(doc)
    subprocess.run([str(Path.home() / ".local/node22/bin/node"), str(ROOT / "docs/report/print.mjs"), str(OUT_HTML), str(OUT_PDF)], check=True)
    print("wrote", OUT_PDF)


if __name__ == "__main__":
    main()
