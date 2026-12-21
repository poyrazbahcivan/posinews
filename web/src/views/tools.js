import { fetchFeed, fetchDigest } from "../api.js";
import { state, recordBlindRating } from "../state.js";
import {
  icon, icons, esc, cleanText, cap, topicLabel, pct,
  safeExternalUrl, highlightLoaded,
} from "../ui.js";

const CLASSROOM_ITEMS = [
  {
    headline: "Lawmakers SLAM reckless spending bill in explosive midnight showdown",
    loaded: ["SLAM", "reckless", "explosive", "showdown"],
    calm: "Lawmakers criticize spending bill during late-night debate",
    note: "Loaded verbs and crisis adjectives trigger outrage without explaining what changed in the bill.",
  },
  {
    headline: "BREAKING: City council blasts landlords as housing crisis spirals out of control",
    loaded: ["BREAKING", "blasts", "crisis", "spirals"],
    calm: "City council criticizes landlords over rising rent complaints",
    note: "Urgent prefixes and metaphors elevate anxiety while masking routine local governance.",
  },
  {
    headline: "Researchers report 18% drop in regional asthma ER visits after electric bus rollout",
    loaded: [],
    calm: "Researchers report 18% drop in regional asthma ER visits after electric bus rollout",
    note: "Neutral reporting states the number, the comparison group, and the cause without emotional exaggeration.",
  },
  {
    headline: "SHOCKING new study reveals you have been drinking water completely wrong",
    loaded: ["SHOCKING", "wrong"],
    calm: "Study examines hydration timing across adult age groups",
    note: "Clickbait framing weaponizes curiosity gaps to force clicks over plain facts.",
  },
];

export async function renderAnalyze() {
  return `
    <section class="page-head">
      <h1>Analyze any headline locally</h1>
      <p class="page-sub">Runs 100% inside your browser via WebAssembly. Nothing you paste is uploaded anywhere.</p>
    </section>

    <section class="panel">
      <form id="analyze-form" class="stack-form">
        <label>Headline or short lead
          <textarea id="analyze-input" name="text" rows="3" maxlength="800" required placeholder="Paste a headline to score for emotional impact, loaded wording, clickbait, and lean estimate"></textarea>
        </label>
        <div class="row-actions">
          <button type="submit" class="pill-btn primary" data-engine-choice="student">Instant score (Student WASM)</button>
          <button type="button" class="pill-btn" data-run-full>Deep score (MiniLM int8 + Heads WASM)</button>
          <button type="button" class="text-btn" data-fill-sample>Try sample headline</button>
        </div>
      </form>
      <div id="analyze-output" class="analyze-out" aria-live="polite">
        <p class="muted">Student WASM loads ~115 KB instantaneously. Deep score downloads the 23 MB int8 MiniLM encoder once and caches it locally.</p>
      </div>
    </section>
  `;
}

export function renderAnalyzeResult(text, res) {
  const p = res.probs;
  const toneEntries = Object.entries(p.tone || {}).sort((a, b) => b[1] - a[1]);
  const topTone = toneEntries[0]?.[0] || "neutral";
  const loaded = p.loaded?.loaded ?? 0;
  const clickbait = p.clickbait?.yes ?? 0;
  const constructive = p.constructive?.["1"] ?? 0;
  const polarizing = p.polarizing?.["1"] ?? 0;
  const leanVal = (p.lean?.right ?? 0) - (p.lean?.left ?? 0);
  const impactVal = (p.tone?.uplifting ?? 0) - (p.tone?.distressing ?? 0);

  const penalty = loaded * 32 + clickbait * 28 + polarizing * 22 + Math.max(0, -impactVal) * 24;
  const bonus = constructive * 12 + Math.max(0, impactVal) * 8;
  const suitScore = Math.round(Math.max(0, Math.min(100, 92 - penalty + bonus)));

  const row = (label, val) => `
    <div class="prob-row">
      <span class="prob-label">${esc(label)}</span>
      <div class="prob-track"><span class="prob-fill" style="width:${Math.round(val * 100)}%"></span></div>
      <span class="prob-val mono">${pct(val)}</span>
    </div>
  `;

  return `
    <div class="result-card">
      <div class="result-head">
        <div>
          <span class="meta-tone" data-tone="${esc(topTone)}">${cap(topTone)}</span>
          <span class="mono result-meta">${esc(res.engine)} | ${res.elapsed_ms} ms | ${esc(res.version)}</span>
        </div>
        <span class="suit-pill">Suitability <strong class="mono">${suitScore}/100</strong></span>
      </div>
      <p class="result-headline">${highlightLoaded(text, res.terms)}</p>
      <div class="why-grid">
        <div>
          <h3>Tone</h3>
          ${Object.entries(p.tone || {}).map(([k, v]) => row(cap(k), v)).join("")}
        </div>
        <div>
          <h3>Signals</h3>
          ${row("Loaded wording", loaded)}
          ${row("Clickbait framing", clickbait)}
          ${row("Constructive", constructive)}
          ${row("Polarizing", polarizing)}
        </div>
        <div>
          <h3>Lean estimate</h3>
          ${Object.entries(p.lean || {}).map(([k, v]) => row(cap(k), v)).join("")}
          <p class="why-note">Net lean <span class="mono">${leanVal >= 0 ? "+" : ""}${leanVal.toFixed(2)}</span> (noisy on single headlines).</p>
        </div>
      </div>
      ${res.terms?.length ? `<p class="why-note">Flagged lexicon terms: ${res.terms.map((t) => `<mark class="loaded-mark">${esc(t)}</mark>`).join(" ")}</p>` : ""}
    </div>
  `;
}

let blindPool = [];
let blindIdx = 0;

export async function renderBlind() {
  if (!blindPool.length) {
    blindPool = await fetchFeed({ mode: "everything", sort: "coverage", limit: 40 });
  }
  const item = blindPool[blindIdx % Math.max(blindPool.length, 1)];
  const count = state.blindRatings.length;
  const agreeCount = state.blindRatings.filter((r) => r.userTone === r.modelTone).length;

  return `
    <section class="page-head">
      <h1>Blind headline rating</h1>
      <p class="page-sub">Judge emotional tone and framing without seeing the publisher or model score first. Helps test where our local model agrees or disagrees with human readers.</p>
    </section>

    <div class="two-col-even">
      <section class="panel" id="blind-card">
        ${item ? `
          <div class="blind-kicker">Headline ${blindIdx % blindPool.length + 1} of ${blindPool.length} (publisher hidden)</div>
          <h2 class="blind-headline">${cleanText(item.original || item.title)}</h2>
          ${item.summary ? `<p class="muted">${cleanText(item.summary)}</p>` : ""}
          <form id="blind-form" class="stack-form" data-story-id="${esc(item.id)}" data-model-tone="${esc(item.tone)}" data-publisher="${esc(item.publisher || item.source_id)}" data-loaded="${esc(item.loaded)}">
            <fieldset>
              <legend>How does this headline feel emotionally?</legend>
              <div class="radio-row">
                <label class="pill-choice"><input type="radio" name="userTone" value="uplifting" required> Uplifting</label>
                <label class="pill-choice"><input type="radio" name="userTone" value="neutral"> Neutral</label>
                <label class="pill-choice"><input type="radio" name="userTone" value="distressing"> Distressing</label>
              </div>
            </fieldset>
            <fieldset>
              <legend>Is the wording emotionally loaded or sensational?</legend>
              <div class="radio-row">
                <label class="pill-choice"><input type="radio" name="userLoaded" value="no" required> Neutral wording</label>
                <label class="pill-choice"><input type="radio" name="userLoaded" value="yes"> Loaded wording</label>
              </div>
            </fieldset>
            <div class="row-actions">
              <button type="submit" class="pill-btn primary">Reveal model &amp; publisher</button>
              <button type="button" class="pill-btn" data-blind-next>Skip</button>
            </div>
          </form>
          <div id="blind-reveal"></div>
        ` : `<p class="muted">No stories loaded for blind rating.</p>`}
      </section>

      <section class="panel">
        <h2>Your blind rating log</h2>
        <div class="diet-stats">
          <div><strong class="mono">${count}</strong><span>rated locally</span></div>
          <div><strong class="mono">${count ? Math.round((agreeCount / count) * 100) + "%" : "N/A"}</strong><span>tone agreement with model</span></div>
        </div>
        <p class="panel-note">Ratings stay on this device. Export them as JSON to contribute to an open, community-verified dataset.</p>
        <div class="row-actions">
          <button type="button" class="pill-btn" data-export-blind>${icon(icons.Download, 15)} Export JSON</button>
        </div>
      </section>
    </div>
  `;
}

export function advanceBlind() {
  blindIdx += 1;
}

export async function renderReading() {
  const hist = state.history || [];
  const total = hist.length;
  const tones = { uplifting: 0, neutral: 0, distressing: 0 };
  const topics = {};
  let sumLoaded = 0, covL = 0, covC = 0, covR = 0;

  for (const h of hist) {
    tones[h.tone] = (tones[h.tone] || 0) + 1;
    topics[h.topic] = (topics[h.topic] || 0) + 1;
    sumLoaded += Number(h.loaded || 0);
    covL += Number(h.left_n || 0);
    covC += Number(h.center_n || 0);
    covR += Number(h.right_n || 0);
  }
  const avgLoaded = total ? sumLoaded / total : 0;
  const covSum = covL + covC + covR;
  const topTopics = Object.entries(topics).sort((a, b) => b[1] - a[1]).slice(0, 6);

  const bar = (label, count, maxVal, cls = "") => `
    <div class="prob-row">
      <span class="prob-label">${esc(label)}</span>
      <div class="prob-track"><span class="prob-fill ${cls}" style="width:${maxVal ? Math.round((count / maxVal) * 100) : 0}%"></span></div>
      <span class="prob-val mono">${count}</span>
    </div>
  `;

  return `
    <section class="page-head">
      <h1>My reading diet</h1>
      <p class="page-sub">Computed strictly on your device from the stories you opened in this browser. Zero server tracking.</p>
    </section>

    ${total === 0 ? `
      <section class="panel empty-state">
        <h2>No reading history yet.</h2>
        <p>Open a few stories from Today's edition to see your emotional tone mix, topic distribution, and perspective balance.</p>
        <a class="pill-btn primary" href="#edition">Go to today's edition</a>
      </section>
    ` : `
      <div class="diet-summary-grid">
        <div class="panel"><span class="kpi-label">Stories read</span><strong class="kpi-val mono">${total}</strong></div>
        <div class="panel"><span class="kpi-label">Avg loaded score</span><strong class="kpi-val mono">${pct(avgLoaded)}</strong></div>
        <div class="panel"><span class="kpi-label">Perspective mix</span><strong class="kpi-val mono">${covSum ? `L ${Math.round(covL/covSum*100)}% / C ${Math.round(covC/covSum*100)}% / R ${Math.round(covR/covSum*100)}%` : "Single-outlet"}</strong></div>
      </div>
      <div class="two-col-even">
        <section class="panel">
          <h2>Emotional tone mix</h2>
          ${bar("Uplifting", tones.uplifting, total, "fill-up")}
          ${bar("Neutral", tones.neutral, total, "fill-neu")}
          ${bar("Distressing", tones.distressing, total, "fill-dis")}
        </section>
        <section class="panel">
          <h2>Top topics</h2>
          ${topTopics.map(([t, n]) => bar(topicLabel(t), n, total)).join("")}
        </section>
      </div>
      <section class="panel">
        <h2>Recent reading log</h2>
        <ul class="plain-list">
          ${hist.slice(0, 12).map((h) => `<li><a href="#story/${esc(h.id)}">${cleanText(h.title)}</a><span class="cell-sub">${esc(h.publisher)} / ${cap(h.tone)}</span></li>`).join("")}
        </ul>
      </section>
    `}
  `;
}

export async function renderClassroom() {
  return `
    <section class="page-head no-print">
      <div>
        <h1>Classroom &amp; media literacy mode</h1>
        <p class="page-sub">Free printable lesson for high school and university classes: spotting loaded language and comparing factual reframes.</p>
      </div>
      <button type="button" class="pill-btn primary" data-print>${icon(icons.Printer, 15)} Print worksheet</button>
    </section>

    <section class="panel worksheet">
      <div class="print-only">
        <h1>PosiNews Media Literacy Worksheet: Spot the Loaded Word</h1>
        <p>Name: ___________________________ Date: _______________ Class: _______________</p>
      </div>
      <h2>Lesson: Emotional tone vs. factual reporting</h2>
      <p class="measure">In Poyraz Bahcivan's 2024 survey (n=97, 68% students, 47.4% aged 12 to 18), 56% of respondents reported feeling emotionally drained after reading the news, even though 52.6% read simply to stay informed. One cause is loaded language: words that tell the reader how to feel before presenting verifiable facts.</p>

      <ol class="quiz-list">
        ${CLASSROOM_ITEMS.map((item, idx) => `
          <li class="quiz-item">
            <div class="quiz-num">Exercise ${idx + 1}</div>
            <p class="quiz-headline">${cleanText(item.headline)}</p>
            <p class="print-lines">Loaded words I spotted: ________________________________________________</p>
            <p class="print-lines">My calm, factual rewrite: ______________________________________________</p>
            <details class="no-print answer-key">
              <summary>Check teacher key &amp; calm rewrite</summary>
              <p><strong>Flagged words:</strong> ${item.loaded.length ? item.loaded.map((w) => `<mark class="loaded-mark">${esc(w)}</mark>`).join(" ") : "None (neutral reporting)"}</p>
              <p><strong>Calm rewrite:</strong> ${cleanText(item.calm)}</p>
              <p class="why-note">${esc(item.note)}</p>
            </details>
          </li>
        `).join("")}
      </ol>
    </section>
  `;
}

export async function renderDigest(p = new URLSearchParams()) {
  const cadence = p.get("cadence") === "weekly" ? "weekly" : "daily";
  const [uplifting, solutions, essential] = await Promise.all([
    fetchDigest("uplifting"),
    fetchDigest("solutions"),
    fetchFeed({ mode: "compare", sort: "coverage", limit: 5 }),
  ]);
  const listHtml = (items) => items.map((s) => `
    <li class="digest-item">
      <a href="#story/${esc(s.id)}">${cleanText(state.prefs.calm && s.calm_title ? s.calm_title : (s.original || s.title))}</a>
      <div class="bright-pub">${esc(s.publisher || s.source_id)} / ${cap(s.tone)} / ${s.n_sources || 1} outlet(s)</div>
      <div class="digest-links"><a href="${safeExternalUrl(s.url)}" target="_blank" rel="noopener noreferrer">Original ${icon(icons.ArrowUpRight, 13)}</a></div>
    </li>
  `).join("") || `<li class="muted">No items available.</li>`;

  return `
    <section class="page-head">
      <div>
        <h1>${cadence === "weekly" ? "Sunday weekly catch-up" : "Daily 3-minute calm brief"}</h1>
        <p class="page-sub">Built for people too tired to chase breaking news every hour. Pick daily or weekly, read the summary, and close the tab.</p>
      </div>
      <div class="row-actions">
        <a class="pill-btn ${cadence === "daily" ? "primary" : ""}" href="#digest?cadence=daily">Daily brief</a>
        <a class="pill-btn ${cadence === "weekly" ? "primary" : ""}" href="#digest?cadence=weekly">Weekly catch-up</a>
        <a class="pill-btn" href="/digest.xml">${icon(icons.Bell, 15)} RSS 2.0</a>
        <a class="pill-btn" href="/digest.html" target="_blank" rel="noopener">Email HTML</a>
        <button type="button" class="pill-btn" data-notify-optin>Browser reminder</button>
      </div>
      <p id="notify-status" class="panel-note" aria-live="polite"></p>
    </section>

    <div class="two-col-even">
      <section class="panel">
        <h2>${cadence === "weekly" ? "Top multi-source stories this week" : "Uplifting progress"}</h2>
        <ol class="digest-list">${listHtml(cadence === "weekly" ? essential : uplifting)}</ol>
      </section>
      <section class="panel">
        <h2>${cadence === "weekly" ? "Best solutions & progress" : "Solutions journalism"}</h2>
        <ol class="digest-list">${listHtml(solutions)}</ol>
      </section>
    </div>

    <section class="panel">
      <h2>Share &amp; social poll prompt</h2>
      <p class="panel-note">Designed for Instagram Stories, TikTok captions, X threads, and friend group chats:</p>
      <pre class="code-box mono">Too tired to follow the news every day? PosiNews packs the week into one calm 5-minute read with zero doomscroll and side-by-side coverage bars: https://posi.poyraz.us/#digest?cadence=weekly</pre>
    </section>
  `;
}
