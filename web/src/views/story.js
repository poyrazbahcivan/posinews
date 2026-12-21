import { fetchStory } from "../api.js";
import { state, recordRead } from "../state.js";
import {
  icon, icons, esc, cleanText, cap, topicLabel, pct, fmtStamp,
  coverageBar, saveButton, highlightLoaded, safeExternalUrl,
} from "../ui.js";

function probRow(label, val) {
  return `
    <div class="prob-row">
      <span class="prob-label">${esc(label)}</span>
      <div class="prob-track"><span class="prob-fill" style="width:${Math.round(Number(val) * 100)}%"></span></div>
      <span class="prob-val mono">${pct(val)}</span>
    </div>
  `;
}

function articleCard(a) {
  const loadedTerms = a.loaded_terms || [];
  const hasCalm = a.calm_title && a.calm_title !== a.title;
  return `
    <article class="outlet-card">
      <div class="outlet-head">
        <div>
          <span class="outlet-name">${esc(a.name || a.source_id)}</span>
          <span class="outlet-side" data-side="${esc(a.side || "unknown")}">${a.side === "unknown" ? "Unrated" : cap(a.side)}</span>
        </div>
        <span class="outlet-date">${fmtStamp(a.published_at)}</span>
      </div>
      <h3><a href="${safeExternalUrl(a.url)}" target="_blank" rel="noopener noreferrer">${highlightLoaded(hasCalm && state.prefs.calm ? a.calm_title : a.title, loadedTerms)} ${icon(icons.ArrowUpRight, 15)}</a></h3>
      ${hasCalm && state.prefs.calm ? `<p class="original-line">Original: ${highlightLoaded(a.title, loadedTerms)}</p>` : ""}
      ${a.summary ? `<p class="outlet-summary">${cleanText(a.summary)}</p>` : ""}
      <details class="why-box">
        <summary>Why this score?</summary>
        <div class="why-grid">
          <div>
            <h4>Tone probabilities</h4>
            ${Object.entries(a.tone_p || {}).map(([k, v]) => probRow(cap(k), v)).join("")}
            <p class="why-note">Uncertainty entropy: <span class="mono">${a.tone_uncertainty ?? "N/A"}</span> (0 = certain, 1 = flat)</p>
          </div>
          <div>
            <h4>Outlet perspective</h4>
            <p class="why-note">${a.side && a.side !== "unknown" ? `${esc(a.name || a.source_id)} is measured ${esc(cap(a.side))} from ${a.lean_n || 0} recent articles.` : `${esc(a.name || a.source_id)} is not rated yet.`} Lean is measured per outlet, not per headline: one headline is too little evidence.</p>
          </div>
          <div>
            <h4>Framing signals</h4>
            ${probRow("Loaded wording", a.loaded)}
            ${probRow("Clickbait framing", a.clickbait)}
            ${probRow("Constructive", a.constructive)}
            ${probRow("Polarizing", a.polarizing)}
            <p class="why-note">Intensity: <span class="mono">${Number(a.intensity || 0).toFixed(2)}</span> / 3.00. Flagged terms: ${loadedTerms.length ? loadedTerms.map((t) => `<mark class="loaded-mark">${esc(t)}</mark>`).join(" ") : "none"}.</p>
          </div>
        </div>
      </details>
      <div class="outlet-foot">
        <a class="text-btn" href="${safeExternalUrl(a.url)}" target="_blank" rel="noopener noreferrer">Read at ${esc(a.name || a.source_id)} ${icon(icons.ArrowUpRight, 14)}</a>
      </div>
    </article>
  `;
}

export async function renderStory(id, backHash = "#edition") {
  const s = await fetchStory(id);
  recordRead(s);

  const arts = s.articles || [];
  const leftArts = arts.filter((a) => a.side === "left");
  const centerArts = arts.filter((a) => a.side === "center");
  const rightArts = arts.filter((a) => a.side === "right");
  const framing = s.framing || { left: [], right: [] };
  const calmActive = state.prefs.calm && s.calm_title;

  return `
    <div class="back-row">
      <a class="text-btn" href="${esc(backHash)}">${icon(icons.ChevronLeft, 16)} Back</a>
      <div class="row-actions">
        <button type="button" class="pill-btn" data-listen>${icon(icons.Headphones, 15)} Listen</button>
        ${saveButton(s.id, state.saved.includes(s.id))}
      </div>
    </div>

    <section class="story-hero">
      <div class="story-meta">
        <span class="meta-topic">${topicLabel(s.topic)}</span>
        <span class="meta-tone" data-tone="${esc(s.tone)}">${cap(s.tone)}</span>
        <span>${s.n_sources} outlet${s.n_sources === 1 ? "" : "s"}</span>
        ${s.blindspot ? `<span class="meta-blind">${cap(s.blindspot)} blindspot</span>` : ""}
      </div>
      <h1>${cleanText(calmActive ? s.calm_title : s.original)}</h1>
      ${calmActive ? `<p class="original-hero">Original headline: ${cleanText(s.original)}</p>` : ""}
      <div class="story-hero-metrics">
        ${coverageBar(s.left_n, s.center_n, s.right_n, s.n_sources)}
        <div class="metric-chips">
          <span>Impact <strong class="mono">${Number(s.impact || 0).toFixed(2)}</strong></span>
          <span>Constructive <strong class="mono">${pct(s.constructive)}</strong></span>
          <span>Loaded <strong class="mono">${pct(s.loaded)}</strong></span>
          <span>Polarizing <strong class="mono">${pct(s.polarizing)}</strong></span>
        </div>
      </div>
      ${s.thumb_url ? `
        <figure class="story-lead-photo">
          <img src="${esc(s.thumb_url)}" alt="${cleanText(s.original)}" loading="eager" decoding="async">
          <figcaption>Image via ${esc(s.publisher || s.source_id)}</figcaption>
        </figure>
      ` : ""}
    </section>

    <section class="panel summary-panel">
      <div class="panel-head">
        <h2>Multi-source summary (local extractive MMR)</h2>
        <div class="tab-group" role="tablist" aria-label="Summary style">
          <button type="button" class="pill-btn primary" role="tab" aria-selected="true" data-sum-tab="brief">Brief</button>
          <button type="button" class="pill-btn" role="tab" aria-selected="false" data-sum-tab="key">Key facts</button>
          <button type="button" class="pill-btn" role="tab" aria-selected="false" data-sum-tab="full">Full</button>
        </div>
      </div>
      <div data-sum-panel="brief" class="summary-body"><p>${cleanText(s.brief || s.summary || s.original)}</p></div>
      <div data-sum-panel="key" class="summary-body" hidden>
        ${(s.key_points || []).length
          ? `<ul class="key-list">${s.key_points.map((pt) => `<li>${cleanText(pt)}</li>`).join("")}</ul>`
          : `<p>${cleanText(s.brief || s.summary || s.original)}</p>`
        }
      </div>
      <div data-sum-panel="full" class="summary-body" hidden><p>${cleanText(s.full_summary || s.brief || s.summary || s.original)}</p></div>
    </section>

    ${(leftArts.length || centerArts.length || rightArts.length) && s.n_sources >= 2 ? `
      <section class="panel">
        <h2>Side-by-side perspective headlines</h2>
        <p class="panel-sub">Headlines grouped by each outlet's measured lean relative to the general-news median.</p>
        <div class="sides-grid">
          <div class="side-col">
            <h3 data-side="left">Left (${leftArts.length})</h3>
            ${leftArts.length ? leftArts.map((a) => `<a class="side-item" href="${safeExternalUrl(a.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(a.name)}</strong><span>${cleanText(a.title)}</span></a>`).join("") : `<p class="muted">No left-side outlet in sample.</p>`}
          </div>
          <div class="side-col">
            <h3 data-side="center">Center (${centerArts.length})</h3>
            ${centerArts.length ? centerArts.map((a) => `<a class="side-item" href="${safeExternalUrl(a.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(a.name)}</strong><span>${cleanText(a.title)}</span></a>`).join("") : `<p class="muted">No center outlet in sample.</p>`}
          </div>
          <div class="side-col">
            <h3 data-side="right">Right (${rightArts.length})</h3>
            ${rightArts.length ? rightArts.map((a) => `<a class="side-item" href="${safeExternalUrl(a.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(a.name)}</strong><span>${cleanText(a.title)}</span></a>`).join("") : `<p class="muted">No right-side outlet in sample.</p>`}
          </div>
        </div>
        ${(framing.left?.length || framing.right?.length) ? `
          <div class="framing-diff">
            <div>
              <span class="framing-label">Distinctive terms (left coverage):</span>
              ${framing.left.length ? framing.left.map((w) => `<span class="term-chip">${esc(w)}</span>`).join("") : `<span class="muted">Insufficient contrast</span>`}
            </div>
            <div>
              <span class="framing-label">Distinctive terms (right coverage):</span>
              ${framing.right.length ? framing.right.map((w) => `<span class="term-chip">${esc(w)}</span>`).join("") : `<span class="muted">Insufficient contrast</span>`}
            </div>
          </div>
        ` : ""}
      </section>
    ` : ""}

    <section class="outlets-section">
      <h2>All outlet reports (${arts.length})</h2>
      <div class="outlets-list">${arts.map(articleCard).join("")}</div>
    </section>
  `;
}
