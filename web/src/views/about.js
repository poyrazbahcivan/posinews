import { esc, pct } from "../ui.js";

function surveyBarsSvg(title, rows) {
  const maxVal = Math.max(...rows.map((r) => r.val), 60);
  const H = 36 + rows.length * 40;
  const bars = rows.map((r, i) => {
    const y = 30 + i * 40;
    const w = (r.val / maxVal) * 320;
    return `
      <text x="0" y="${y + 16}" class="svg-lbl-lg">${esc(r.label)}</text>
      <rect x="190" y="${y}" width="320" height="20" rx="4" fill="var(--surface)"/>
      <rect x="190" y="${y}" width="${w.toFixed(1)}" height="20" rx="4" fill="${r.accent ? "var(--accent)" : "var(--cov-l)"}"/>
      <text x="522" y="${y + 15}" class="svg-mono">${r.val}%</text>
    `;
  }).join("");
  return `
    <figure class="survey-fig">
      <figcaption>${esc(title)}</figcaption>
      <svg viewBox="0 0 580 ${H}" role="img" aria-label="${esc(title)}">${bars}</svg>
    </figure>
  `;
}

export async function renderResearch() {
  return `
    <section class="page-head">
      <h1>Research: addressing news-induced anxiety</h1>
      <p class="page-sub">PosiNews v2 rebuilds Poyraz Bahcivan's November 2024 study into a fully local, measurable ML and embedded inference system.</p>
    </section>

    <section class="panel prose">
      <h2>The core question</h2>
      <p>Sentiment polarity does not equal emotional impact. A story phrased with calm, neutral words about a deadly disaster still creates anxiety, while an honest story about a policy solution to a hard problem feels constructive. PosiNews separates emotional tone, intensity, polarization, constructive framing, loaded wording, clickbait, and perspective lean rather than collapsing everything into positive vs negative.</p>
      <p>Earlier positive-news outlets felt shallow and escapist by ignoring global events. PosiNews keeps hard news accessible inside a finite daily edition, lets readers dial emotional intensity, rewords sensationalist prefixes only when meaning is preserved, and shows how outlets across the spectrum cover the same event.</p>
    </section>

    <div class="two-col-even">
      <section class="panel">
        ${surveyBarsSvg("Emotional reaction after reading news (2024 survey, n=97)", [
          { label: "Drained / overwhelmed", val: 56.0, accent: true },
          { label: "Informed", val: 27.8 },
          { label: "Indifferent", val: 15.5 },
          { label: "Positive", val: 1.0 },
        ])}
        <p class="panel-note">Mean self-reported overwhelm score: <strong class="mono">6.49 / 10</strong>. Source: Addressing News-Induced Anxiety (Bahcivan, Nov 2024).</p>
      </section>
      <section class="panel">
        ${surveyBarsSvg("Primary news platform (2024 survey, n=97)", [
          { label: "Social media", val: 45.4, accent: true },
          { label: "Mobile news apps", val: 19.6 },
          { label: "Websites", val: 18.6 },
          { label: "Other / mixed", val: 16.4 },
        ])}
        <p class="panel-note">Follows news daily: <strong class="mono">46.4%</strong>; several times/week: <strong class="mono">26.8%</strong>. Politics is most followed (<strong class="mono">50.5%</strong>), followed by social/cultural (<strong class="mono">25.8%</strong>). Motivation: <strong class="mono">52.6%</strong> want to stay informed. Sample: 68% students, 47.4% aged 12 to 18, 5 continents.</p>
      </section>
    </div>

    <section class="panel prose">
      <h2>Design principles derived from the research</h2>
      <ul class="clean-bullets">
        <li><strong>Finite daily edition:</strong> replaces doomscrolling with an explicit end state.</li>
        <li><strong>Emotional tone separated from factuality:</strong> never claims a calm headline is more factual, and always links to the publisher.</li>
        <li><strong>Reference neutrality transparency:</strong> cites published media-bias charts for context while keeping PosiNews's model-measured lean distinct.</li>
        <li><strong>Privacy by architecture:</strong> inference runs on-device via ONNX + C99/WASM; reading diets and preferences never leave localStorage.</li>
      </ul>
    </section>
  `;
}

export async function renderMethods(stats) {
  const meta = stats.meta || {};
  const metrics = meta.metrics || {};
  const heads = metrics.heads || {};
  const eng = meta.engine || {};
  const stu = meta.student || {};

  const headRows = Object.entries(heads).map(([name, h]) => `
    <tr>
      <td><strong>${esc(name)}</strong><div class="cell-sub">${esc(h.selected || "")}</div></td>
      <td>${esc(h.split || "")}</td>
      <td class="mono">${h.accuracy != null ? h.accuracy.toFixed(3) : "N/A"}</td>
      <td class="mono">${h.macro_f1 != null ? h.macro_f1.toFixed(3) : "N/A"}</td>
      <td class="mono">${h.tfidf_baseline_macro_f1 != null ? h.tfidf_baseline_macro_f1.toFixed(3) : "N/A"}</td>
      <td class="mono">${h.ece != null ? h.ece.toFixed(3) : "N/A"}</td>
    </tr>
  `).join("");

  const stuRows = Object.entries(stu.heads || {}).map(([name, h]) => `
    <tr>
      <td><strong>${esc(name)}</strong></td>
      <td class="mono">${h.vs_ground_truth?.macro_f1?.toFixed(3) ?? "N/A"}</td>
      <td class="mono">${h.vs_ground_truth?.accuracy?.toFixed(3) ?? "N/A"}</td>
      <td class="mono">${pct(h.fidelity_vs_full_model)}</td>
      <td class="mono">${h.int8_weight_bytes ? (h.int8_weight_bytes / 1024).toFixed(1) + " KB" : "N/A"}</td>
    </tr>
  `).join("");

  const tM4 = eng.targets?.cortex_m4;
  const tRv = eng.targets?.riscv32_rv32imc;

  return `
    <section class="page-head">
      <h1>Model card, embedded engine &amp; API</h1>
      <p class="page-sub">Honest held-out metrics, calibration error, backbone ablations, embedded C99/WASM/MCU footprint, and the local brand-suitability API contract.</p>
    </section>

    <section class="panel">
      <h2>8-head classifier evaluation (backbone: <span class="mono">${esc(metrics.backbone || "all-MiniLM-L6-v2")}</span>)</h2>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Head</th>
              <th>Held-out split</th>
              <th>Acc</th>
              <th>Macro-F1</th>
              <th>TF-IDF F1</th>
              <th>ECE</th>
            </tr>
          </thead>
          <tbody>${headRows || `<tr><td colspan="6" class="muted">Run ablation_full.py to populate metrics.</td></tr>`}</tbody>
        </table>
      </div>
      <p class="panel-note">Teacher corpus: 8,340 headlines labeled with Claude Sonnet, audited on 600 held-out items by Claude Opus (Cohen's kappa 0.73 to 0.87). Political lean is evaluated strictly on the Baly media split (unseen outlets); single-headline lean is noisy and reported honestly. Commercial caveat: BABE and Baly/AllSides are research datasets and must be retrained on commercially licensed labels before charging money.</p>
    </section>

    <div class="two-col-even">
      <section class="panel">
        <h2>Embedded C99 / WASM / MCU footprint</h2>
        <div class="table-wrap">
          <table class="data-table compact">
            <thead>
              <tr><th>Target</th><th>Heads .text</th><th>Student .text</th><th>Static RAM</th></tr>
            </thead>
            <tbody>
              <tr>
                <td>WASM (browser)</td>
                <td class="mono">${eng.wasm_bytes ? (eng.wasm_bytes / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">${eng.student_wasm_bytes ? (eng.student_wasm_bytes / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">0 malloc</td>
              </tr>
              <tr>
                <td>ARM Cortex-M4</td>
                <td class="mono">${tM4 ? (tM4.heads.text / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">${tM4 ? (tM4.student.text / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">${tM4 ? (tM4.heads.bss / 1024).toFixed(1) + " KB" : "N/A"}</td>
              </tr>
              <tr>
                <td>RISC-V (ESP32-C3)</td>
                <td class="mono">${tRv ? (tRv.heads.text / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">${tRv ? (tRv.student.text / 1024).toFixed(1) + " KB" : "N/A"}</td>
                <td class="mono">${tRv ? (tRv.heads.bss / 1024).toFixed(1) + " KB" : "N/A"}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="panel-note">Host latency (median): heads <strong class="mono">${eng.heads_median_us ?? "N/A"} us</strong>, student <strong class="mono">${eng.student_median_us ?? "N/A"} us</strong>. Cross-compiled only; not yet flashed to physical MCU hardware.</p>
      </section>

      <section class="panel">
        <h2>Transformer-free student (FNV-1a, B=8192)</h2>
        <div class="table-wrap">
          <table class="data-table compact">
            <thead>
              <tr><th>Head</th><th>F1</th><th>Acc</th><th>Fidelity</th><th>Weights</th></tr>
            </thead>
            <tbody>${stuRows}</tbody>
          </table>
        </div>
        <p class="panel-note">Runs from raw headline text with zero transformer download inside the ESP32-C3 firmware and MV3 browser extension.</p>
      </section>
    </div>

    <section class="panel">
      <h2>Brand-suitability &amp; contextual tone API demo (F4)</h2>
      <p class="panel-note">Both <a href="#analyze">#analyze</a> and this interactive demo run 100% on your own device via WebAssembly (zero server CPU). Server-side <span class="mono">POST /v1/analyze</span> and <span class="mono">POST /v1/suitability</span> require an API key on public traffic. Schema exposed at <a href="/openapi.json" target="_blank" rel="noopener"><span class="mono">/openapi.json</span></a>.</p>
      <form id="api-demo-form" class="stack-form">
        <label>Preview <span class="mono">/v1/suitability</span> payload (runs locally in browser)
          <input name="text" type="text" maxlength="400" value="Scientists expand solar microgrids delivering clean power to rural clinics">
        </label>
        <div class="row-actions"><button type="submit" class="pill-btn primary">Run local demo</button></div>
      </form>
      <pre id="api-demo-out" class="code-box mono">{ "hint": "Click Run local demo to score this headline in your browser via student.wasm." }</pre>
    </section>
  `;
}
