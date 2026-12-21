import { esc, pct, cap } from "../ui.js";

function surveyBarsSvg(title, rows) {
  const maxVal = 100;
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
      <h1>Addressing news-induced anxiety</h1>
      <p class="page-sub">PosiNews v2 rebuilds Poyraz Bahcivan's November 2024 study into a fully local, measurable ML and embedded inference system.</p>
    </section>

    <section class="panel prose">
      <h2>The core question</h2>
      <p>Sentiment polarity does not equal emotional impact. A story phrased with calm, neutral words about a deadly disaster still creates anxiety, while an honest story about a policy solution to a hard problem feels constructive. PosiNews separates emotional tone, intensity, polarization, constructive framing, loaded wording, clickbait, and perspective lean rather than collapsing everything into positive vs negative.</p>
      <p>The original study used a convenience sample. It did not measure whether PosiNews reduces anxiety. PosiNews keeps hard news accessible inside a finite daily edition, lets readers dial emotional intensity, applies conservative wording edits and keeps originals visible, and shows how outlets across the spectrum cover the same event.</p>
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
          { label: "Remainder (derived)", val: 16.4 },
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

  const f3 = (v) => (v != null ? Number(v).toFixed(3) : "N/A");
  const headRows = Object.entries(heads).map(([name, h]) => `
    <tr>
      <td><strong>${esc(cap(name))}</strong><div class="cell-sub">${esc(h.selected || "")}</div></td>
      <td>${esc(h.split || "")}</td>
      <td class="mono">${f3(h.accuracy)}</td>
      <td class="mono">${f3(h.macro_f1)}</td>
      <td class="mono">${f3(h.live_consensus_macro_f1)}</td>
      <td class="mono">${f3(h.tfidf_baseline_macro_f1)}</td>
      <td class="mono">${f3(h.ece)}</td>
    </tr>
  `).join("");
  const ta = metrics.teacher_agreement_audit || {};
  const tl = metrics.teacher_agreement_live || {};
  const agreeRows = ["tone", "polarizing", "constructive", "topic"].map((k) => `
    <tr><td>${esc(cap(k))}</td>
      <td class="mono">${ta[k] ? pct(ta[k].agreement) + " / " + f3(ta[k].kappa) : "N/A"}</td>
      <td class="mono">${tl[k] ? pct(tl[k].agreement) + " / " + f3(tl[k].kappa) : "N/A"}</td></tr>`).join("");
  const cl = metrics.clustering || {};
  const ol = metrics.outlet_lean || {};
  const olB = ol.baly_test_outlets || {};
  const olL = ol.live_outlets_vs_reference || {};
  const sl = metrics.slant_negative_result || {};
  const enc = metrics.encoder || {};
  const lean = heads.lean || {};

  const stuRows = Object.entries(stu.heads || {}).map(([name, h]) => `
    <tr>
      <td><strong>${esc(cap(name))}</strong></td>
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
      <p class="page-sub">See how the classifiers performed on held-out headlines, how much memory they need and where their predictions can fail.</p>
    </section>

    <section class="panel">
      <h2>How well each model does on headlines it never saw</h2>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>Model</th><th>Test set</th><th>Acc</th><th>Macro-F1</th><th>Live 2026 F1</th><th>Word-count baseline F1</th><th>Calibration error</th></tr>
          </thead>
          <tbody>${headRows || `<tr><td colspan="7" class="muted">Metrics not built yet.</td></tr>`}</tbody>
        </table>
      </div>
      <p class="panel-note">Encoder: ${esc(enc.base_model || metrics.backbone || "")}, fine-tuned on all eight tasks at once on a desktop CPU, then exported to 8-bit ONNX. Tone, intensity, polarizing, constructive and topic are distilled from ${(metrics.teacher_corpus?.n_labelled || 0).toLocaleString()} headlines labelled by Claude Sonnet; their test items are scored where Sonnet and Opus agree. Live 2026 F1 uses the newest RSS headlines, collected after every training item.</p>
    </section>

    <div class="two-col-even">
      <section class="panel">
        <h2>Are the labels any good?</h2>
        <div class="table-wrap">
          <table class="data-table compact">
            <thead><tr><th>Label</th><th>Audit set: agree / kappa</th><th>Live 2026: agree / kappa</th></tr></thead>
            <tbody>${agreeRows}</tbody>
          </table>
        </div>
        <p class="panel-note">Two different models labelled the same held-out headlines independently. High agreement means the task is well defined; the small models are graded on items where both agree.</p>
      </section>

      <section class="panel">
        <h2>Grouping articles into stories</h2>
        <dl class="kv">
          <dt>Matcher</dt><dd>Learned same-event model: similarity, shared words, shared names, time gap</dd>
          <dt>Held-out pairs</dt><dd class="mono">${cl.test_pairs ?? "N/A"}</dd>
          <dt>Precision / recall</dt><dd class="mono">${f3(cl.test?.precision)} / ${f3(cl.test?.recall)}</dd>
          <dt>F1</dt><dd><span class="mono">${f3(cl.test?.f1)}</span> (similarity alone: <span class="mono">${f3(cl.baselines?.cosine?.test?.f1)}</span>)</dd>
        </dl>
        <p class="panel-note">Pairs of articles from different outlets, judged "same event or not" by Claude, fitted on one half and scored on the other. Scores are reweighted to how often each kind of pair really occurs, where only about 4% of pairs are the same event. Grouping uses a separate frozen encoder, because fine-tuning for tone made unrelated political headlines look alike.</p>
      </section>
    </div>

    <section class="panel">
      <h2>Political lean: measured per outlet, not per headline</h2>
      <dl class="kv">
        <dt>Single headline, unseen outlets</dt><dd><span class="mono">${f3(lean.macro_f1)}</span> macro-F1 (word-count baseline <span class="mono">${f3(lean.tfidf_baseline_macro_f1)}</span>, chance <span class="mono">0.333</span>)</dd>
        <dt>Outlet ranking, unseen research outlets</dt><dd><span class="mono">${f3(olB.spearman)}</span> Spearman over ${olB.n_outlets ?? "N/A"} outlets</dd>
        <dt>Outlet ranking, our live panel</dt><dd><span class="mono">${f3(olL.spearman)}</span> Spearman vs published consensus placements, ${olL.n_outlets ?? "N/A"} outlets with ${olL.min_articles ?? "N/A"}+ articles</dd>
      </dl>
      <p class="panel-note">A single headline carries too little signal to place it politically, so PosiNews never labels one. Aggregated over an outlet's recent articles, the signal becomes usable. Published placements (AllSides, Ad Fontes, MBFC) are used only to check this ranking, never to train it.</p>
    </section>

    <section class="panel">
      <h2>What did not work</h2>
      <ul class="clean-bullets">
        <li><strong>Politicians' language as a lean signal.</strong> A classifier trained on ${(sl.n || 0).toLocaleString()} tweets by all 99 senators predicts party at <span class="mono">${f3(sl.senator_held_out_macro_f1_mean)}</span> macro-F1 on senators it never saw, but its outlet ranking did not transfer to news headlines. Dropped.</li>
        <li><strong>Frozen embeddings for tone.</strong> Light heads on a frozen MiniLM encoder reached <span class="mono">0.682</span> tone F1 on the 600-item audit set. Fine-tuning bge-small on all eight tasks raised it to <span class="mono">${f3(heads.tone?.audit_consensus_macro_f1)}</span> on the same items.</li>
        <li><strong>Per-headline lean.</strong> On unseen outlets a single headline scores <span class="mono">${f3(lean.macro_f1)}</span> macro-F1, no better than a word-count baseline (<span class="mono">${f3(lean.tfidf_baseline_macro_f1)}</span>), so lean is only shown as an outlet-level aggregate.</li>
      </ul>
    </section>

    <div class="two-col-even">
      <section class="panel">
        <h2>Embedded C99 / WASM / MCU footprint</h2>
        <div class="table-wrap">
          <table class="data-table compact">
            <thead>
              <tr><th>Target</th><th>Heads .text</th><th>Student .text</th><th>Heads BSS</th></tr>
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
      <h2>Brand-suitability &amp; contextual tone API</h2>
      <p class="panel-note">Both <a href="#analyze">#analyze</a> and this interactive demo run entirely on your own device via WebAssembly (no server compute). Server-side <span class="mono">POST /v1/analyze</span> and <span class="mono">POST /v1/suitability</span> require an API key on public traffic. Schema exposed at <a href="/openapi.json" target="_blank" rel="noopener"><span class="mono">/openapi.json</span></a>.</p>
      <form id="api-demo-form" class="stack-form">
        <label>Headline to score (same payload as the suitability endpoint; runs in your browser)
          <input name="text" type="text" maxlength="400" value="Scientists expand solar microgrids delivering clean power to rural clinics">
        </label>
        <div class="row-actions"><button type="submit" class="pill-btn primary">Run local demo</button></div>
      </form>
      <pre id="api-demo-out" class="code-box mono">{ "hint": "Click Run local demo to score this headline in your browser via student.wasm." }</pre>
    </section>
  `;
}
