import { fetchFeed, fetchDigest } from "../api.js";
import { state } from "../state.js";
import {
  icon, icons, esc, topicLabel, cap, fmtDate, fmtStamp,
  coverageBar, saveButton, headlineFor, cleanText,
} from "../ui.js";

const MODE_LABELS = {
  uplifting: "Uplifting",
  balanced: "Balanced",
  everything: "Everything",
  solutions: "Solutions",
  compare: "Multi-source",
  gaps: "Blindspots",
};

const QUICK_TOPICS = ["", "world", "politics", "economy_business", "science_tech", "health", "environment_climate", "culture_media", "sports"];

function storyRow(s) {
  const calmActive = state.prefs.calm && s.calm_title;
  const ns = s.n_sources || 1;
  return `
    <article class="story-row">
      <div class="story-main">
        <div class="story-meta">
          <span class="meta-topic">${topicLabel(s.topic)}</span>
          <span class="meta-tone" data-tone="${esc(s.tone)}">${cap(s.tone)}</span>
          ${calmActive ? `<span class="meta-calm">Calmed headline</span>` : ""}
          ${s.blindspot ? `<span class="meta-blind">${cap(s.blindspot)} blindspot</span>` : ""}
        </div>
        <h2 class="story-title"><a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a></h2>
        ${s.summary ? `<p class="story-excerpt">${cleanText(s.summary)}</p>` : ""}
        <div class="story-byline">
          <span>${esc(s.publisher || s.source_id)}</span>
          <span aria-hidden="true">/</span>
          <span>${fmtStamp(s.last_seen)}</span>
          ${s.constructive >= 0.55 ? `<span aria-hidden="true">/</span><span>Constructive</span>` : ""}
        </div>
      </div>
      <div class="story-side">
        ${saveButton(s.id, state.saved.includes(s.id))}
        ${ns > 1
          ? `<a class="story-cov-link" href="#story/${esc(s.id)}">${coverageBar(s.left_n, s.center_n, s.right_n, ns)}<span class="cov-cta">${ns} outlets ${icon(icons.ArrowRight, 14)}</span></a>`
          : `<span class="single-outlet">1 outlet</span>`
        }
      </div>
    </article>
  `;
}

function buildHref(page, p, changes) {
  const x = new URLSearchParams(p);
  x.delete("offset");
  for (const [k, v] of Object.entries(changes)) {
    if (v === null || v === "" || v === undefined) x.delete(k);
    else x.set(k, String(v));
  }
  return `#${page}${x.size ? "?" + x.toString() : ""}`;
}

export async function renderEdition(page, p, stats, sources) {
  const compare = page === "coverage";
  const defaultMode = compare ? "compare" : (state.prefs.defaultMode || "balanced");
  const mode = p.get("mode") || defaultMode;
  const offset = Number(p.get("offset") || 0);
  const queryParams = {
    mode,
    offset,
    limit: 13,
    topic: p.get("topic") || "",
    tone: p.get("tone") || "",
    lean: p.get("lean") || "",
    source: p.get("source") || "",
    q: p.get("q") || "",
    sort: p.get("sort") || "edition",
    days: p.get("days") || "3650",
  };

  const [items, bright] = await Promise.all([fetchFeed(queryParams), fetchDigest("uplifting")]);
  const muted = new Set(state.prefs.mutedTopics || []);
  const visible = (p.get("topic") ? items : items.filter((s) => !muted.has(s.topic)));
  const pageItems = visible.slice(0, 12);
  const hasMore = visible.length > 12;

  const modes = compare ? ["compare", "gaps"] : ["uplifting", "balanced", "everything", "solutions"];
  const activeTopic = p.get("topic") || "";
  const topicSet = [...QUICK_TOPICS];
  for (const t of (stats.topics || [])) {
    if (activeTopic === t && !topicSet.includes(t)) topicSet.push(t);
  }
  const filtersOpen = ["filters", "q", "tone", "lean", "source", "sort"].some((k) => p.has(k));
  const lastRun = stats.runs?.[0]?.finished_at;

  const topicOptions = [`<option value="">All topics</option>`]
    .concat((stats.topics || []).map((t) => `<option value="${esc(t)}" ${activeTopic === t ? "selected" : ""}>${topicLabel(t)}</option>`))
    .join("");
  const sourceOptions = [`<option value="">All outlets</option>`]
    .concat(sources.map((s) => `<option value="${esc(s.id)}" ${p.get("source") === s.id ? "selected" : ""}>${esc(s.name)}</option>`))
    .join("");

  const emptyBlock = `
    <div class="empty-state">
      <h2>No stories match these filters.</h2>
      <p>Try widening the mood dial or clearing search filters.</p>
      <a class="pill-btn primary" href="#${page}">Reset view</a>
    </div>
  `;

  const endMarker = !hasMore && pageItems.length > 0 ? `
    <section class="edition-end" aria-label="End of edition">
      <div class="end-icon">${icon(icons.Check, 22)}</div>
      <div>
        <h2>You are caught up for today.</h2>
        <p>PosiNews is a finite edition designed against doomscrolling. You scanned ${offset + pageItems.length} curated stories scored locally across ${stats.totals?.sources || 0} outlets.</p>
        <div class="end-actions">
          <a class="pill-btn" href="#digest">Daily brief &amp; RSS</a>
          <a class="pill-btn" href="#reading">My reading diet</a>
          <a class="pill-btn" href="#blind">Try blind rating</a>
        </div>
      </div>
    </section>
  ` : "";

  const brightAside = `
    <aside class="bright-col" aria-label="Bright spots">
      <div class="bright-head">
        <h2>Bright spots</h2>
        <p>Uplifting, low-load reports</p>
      </div>
      <ol class="bright-list">
        ${bright.map((s, idx) => `
          <li>
            <span class="bright-num mono">${idx + 1}</span>
            <div>
              <a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a>
              <div class="bright-pub">${esc(s.publisher || s.source_id)}</div>
            </div>
          </li>
        `).join("") || `<li class="muted">No uplifting stories in this window.</li>`}
      </ol>
      <div class="bright-actions">
        <button type="button" class="text-btn" data-listen>${icon(icons.Headphones, 16)} Listen to brief</button>
        <a class="text-btn" href="#digest">Open daily digest ${icon(icons.ArrowRight, 15)}</a>
      </div>
      <div class="bright-meta">
        <div class="meta-stat"><span class="mono">${stats.totals?.articles ?? 0}</span><span>articles scored locally</span></div>
        <div class="meta-stat"><span class="mono">${stats.totals?.sources ?? 0}</span><span>outlets in sample</span></div>
        <div class="meta-stat"><span class="mono">${esc(stats.runs?.[0]?.model_version || "local")}</span><span>model version</span></div>
      </div>
    </aside>
  `;

  return `
    <section class="masthead">
      <div class="masthead-top">
        <div>
          <h1>${compare ? "Blindspots &amp; coverage" : "Today's edition"}</h1>
          <p class="masthead-sub">${lastRun ? fmtDate(lastRun, true) : "Local edition"} | ${stats.totals?.stories ?? 0} clustered stories, zero infinite scroll</p>
        </div>
        <div class="masthead-actions">
          <button type="button" class="pill-btn" data-listen>${icon(icons.Headphones, 16)} Listen</button>
          <a class="pill-btn" href="/digest.xml">${icon(icons.Bell, 16)} RSS</a>
        </div>
      </div>
      <div class="mood-dial" role="navigation" aria-label="Mood dial">
        ${modes.map((m) => `<a class="pill-btn ${mode === m ? "primary" : ""}" ${mode === m ? 'aria-current="true"' : ""} href="${esc(buildHref(page, p, { mode: m }))}">${MODE_LABELS[m]}</a>`).join("")}
      </div>
    </section>

    <div class="topic-bar">
      <div class="topic-scroll" role="navigation" aria-label="Topics">
        ${topicSet.map((t) => `<a href="${esc(buildHref(page, p, { topic: t }))}" ${t === activeTopic ? 'aria-current="true"' : ""}>${topicLabel(t)}</a>`).join("")}
      </div>
      <button type="button" class="filter-toggle" data-filter aria-expanded="${filtersOpen}" aria-controls="filters">
        ${icon(icons.SlidersHorizontal, 16)} Filters
      </button>
    </div>

    <form id="filters" class="filters-panel" ${filtersOpen ? "" : "hidden"}>
      <label>Search
        <input name="q" type="search" maxlength="120" placeholder="Keywords" value="${esc(p.get("q") || "")}">
      </label>
      <label>Topic
        <select name="topic">${topicOptions}</select>
      </label>
      <label>Outlet
        <select name="source">${sourceOptions}</select>
      </label>
      <label>Tone
        <select name="tone">
          <option value="">Any tone</option>
          <option value="uplifting" ${p.get("tone") === "uplifting" ? "selected" : ""}>Uplifting</option>
          <option value="neutral" ${p.get("tone") === "neutral" ? "selected" : ""}>Neutral</option>
          <option value="distressing" ${p.get("tone") === "distressing" ? "selected" : ""}>Distressing</option>
        </select>
      </label>
      <label>Perspective
        <select name="lean">
          <option value="">Any perspective</option>
          <option value="left" ${p.get("lean") === "left" ? "selected" : ""}>Includes left</option>
          <option value="center" ${p.get("lean") === "center" ? "selected" : ""}>Includes center</option>
          <option value="right" ${p.get("lean") === "right" ? "selected" : ""}>Includes right</option>
        </select>
      </label>
      <label>Sort
        <select name="sort">
          <option value="edition" ${(p.get("sort") || "edition") === "edition" ? "selected" : ""}>Balanced edition</option>
          <option value="coverage" ${p.get("sort") === "coverage" ? "selected" : ""}>Most outlets</option>
          <option value="latest" ${p.get("sort") === "latest" ? "selected" : ""}>Latest</option>
        </select>
      </label>
      <label class="check-label">
        <input type="checkbox" name="calm" ${state.prefs.calm ? "checked" : ""}>
        Calmer headlines
      </label>
      <div class="filter-btns">
        <button type="submit" class="pill-btn primary">Apply</button>
        <a class="text-btn" href="#${page}">Reset</a>
      </div>
    </form>

    ${compare ? `<p class="disclosure">Blindspot flags mark stories covered by at least 4 sampled outlets where one side has zero articles and the opposite side holds at least half. Other outlets outside our 39-feed sample may have covered them.</p>` : ""}

    <div class="edition-grid">
      <section class="story-list" aria-label="Stories">
        ${pageItems.slice(0, 4).map(storyRow).join("") || emptyBlock}
      </section>
      ${brightAside}
    </div>
    ${pageItems.length > 4 ? `
      <section class="edition-continued" aria-label="More stories">
        ${pageItems.slice(4).map(storyRow).join("")}
      </section>
    ` : ""}
    ${(offset > 0 || hasMore) ? `
      <nav class="pager" aria-label="Pagination">
        ${offset > 0 ? `<a class="pill-btn" href="${esc(buildHref(page, p, { offset: Math.max(0, offset - 12) }))}">Previous 12</a>` : "<span></span>"}
        ${hasMore ? `<a class="pill-btn" href="${esc(buildHref(page, p, { offset: offset + 12 }))}">Next 12 ${icon(icons.ArrowRight, 15)}</a>` : ""}
      </nav>
    ` : ""}
    ${endMarker}
  `;
}

export async function renderSaved(stats) {
  const savedItems = state.saved.length
    ? await fetchFeed({ ids: state.saved.join(","), mode: "everything", limit: 100 })
    : [];
  const muted = new Set(state.prefs.mutedTopics || []);
  const topics = stats.topics || [];

  return `
    <section class="page-head">
      <h1>Saved &amp; preferences</h1>
      <p class="page-sub">All preferences, bookmarks, and reading history stay strictly in your browser.</p>
    </section>

    <div class="two-col-even">
      <section class="panel">
        <h2>On-device preferences</h2>
        <form id="prefs-form" class="stack-form">
          <label>Default mood dial
            <select name="defaultMode">
              ${["uplifting", "balanced", "everything", "solutions"].map((m) => `<option value="${m}" ${state.prefs.defaultMode === m ? "selected" : ""}>${MODE_LABELS[m]}</option>`).join("")}
            </select>
          </label>
          <label>Theme
            <select name="theme">
              <option value="auto" ${state.prefs.theme === "auto" ? "selected" : ""}>Match system</option>
              <option value="light" ${state.prefs.theme === "light" ? "selected" : ""}>Light (daytime paper)</option>
              <option value="dark" ${state.prefs.theme === "dark" ? "selected" : ""}>Dark (night reading)</option>
            </select>
          </label>
          <label class="check-label">
            <input type="checkbox" name="calm" ${state.prefs.calm ? "checked" : ""}>
            Show calmed headlines when available (original always preserved)
          </label>
          <fieldset class="topic-mutes">
            <legend>Mute topics from your edition</legend>
            <div class="mute-grid">
              ${topics.map((t) => `<label class="check-label"><input type="checkbox" name="mute" value="${esc(t)}" ${muted.has(t) ? "checked" : ""}>${topicLabel(t)}</label>`).join("")}
            </div>
          </fieldset>
          <div class="row-actions">
            <button type="submit" class="pill-btn primary">Save preferences</button>
            <button type="button" class="pill-btn" data-clear-local>Clear all local data</button>
          </div>
        </form>
      </section>

      <section class="panel">
        <h2>Saved stories (${savedItems.length})</h2>
        ${savedItems.length
          ? `<div class="saved-list">${savedItems.map((s) => `
              <div class="saved-item">
                <div>
                  <a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a>
                  <div class="bright-pub">${esc(s.publisher || s.source_id)} / ${cap(s.tone)}</div>
                </div>
                ${saveButton(s.id, true)}
              </div>
            `).join("")}</div>`
          : `<p class="muted">No saved stories yet. Click the bookmark button on any headline to keep it here.</p>`
        }
      </section>
    </div>
  `;
}
