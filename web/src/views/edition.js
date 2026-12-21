import { fetchFeed, fetchDigest } from "../api.js";
import { state } from "../state.js";
import {
  icon, icons, esc, topicLabel, cap, fmtDate, fmtStamp,
  coverageBar, saveButton, headlineFor, cleanText,
} from "../ui.js";

const MODE_LABELS = {
  balanced: "Balanced",
  uplifting: "Uplifting",
  solutions: "Solutions",
  everything: "Everything",
  compare: "Multi-source",
  gaps: "Blindspots",
};

const QUICK_TOPICS = ["", "world", "politics", "economy_business", "science_tech", "health", "environment_climate", "culture_media", "sports"];

function buildHref(page, p, changes) {
  const x = new URLSearchParams(p);
  x.delete("offset");
  for (const [k, v] of Object.entries(changes)) {
    if (v === null || v === "" || v === undefined) x.delete(k);
    else x.set(k, String(v));
  }
  return `#${page}${x.size ? "?" + x.toString() : ""}`;
}

function heroCard(s) {
  const ns = s.n_sources || 1;
  const calmActive = state.prefs.calm && s.calm_title;
  return `
    <article class="hero-card">
      ${s.thumb_url ? `
        <a class="hero-media" href="#story/${esc(s.id)}">
          <img src="${esc(s.thumb_url)}" alt="${esc(headlineFor(s, state.prefs.calm))}" loading="eager" decoding="async">
          <span class="media-credit">${esc(s.publisher || s.source_id)}</span>
        </a>
      ` : ""}
      <div class="hero-body">
        <div class="story-meta">
          <span class="meta-topic">${topicLabel(s.topic)}</span>
          <span class="meta-tone" data-tone="${esc(s.tone)}">${cap(s.tone)}</span>
          ${calmActive ? `<span class="meta-calm">Calmed</span>` : ""}
          ${s.blindspot ? `<span class="meta-blind">${cap(s.blindspot)} blindspot</span>` : ""}
        </div>
        <h2 class="hero-title"><a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a></h2>
        ${s.summary ? `<p class="hero-excerpt">${cleanText(s.summary)}</p>` : ""}
        <div class="hero-foot">
          <div class="story-byline">
            <span>${esc(s.publisher || s.source_id)}</span>
            <span aria-hidden="true">/</span>
            <span>${fmtStamp(s.last_seen)}</span>
          </div>
          <div class="hero-tools">
            ${ns > 1 ? `<a class="story-cov-link" href="#story/${esc(s.id)}">${coverageBar(s.left_n, s.center_n, s.right_n, ns)}<span class="cov-cta">${ns} outlets ${icon(icons.ArrowRight, 13)}</span></a>` : ""}
            ${saveButton(s.id, state.saved.includes(s.id))}
          </div>
        </div>
      </div>
    </article>
  `;
}

function photoCard(s, compact = false, eager = false) {
  const ns = s.n_sources || 1;
  return `
    <article class="photo-card ${compact ? "compact" : ""}">
      ${s.thumb_url ? `
        <a class="card-media" href="#story/${esc(s.id)}">
          <img src="${esc(s.thumb_url)}" alt="${esc(headlineFor(s, state.prefs.calm))}" loading="${eager ? "eager" : "lazy"}" decoding="${eager ? "sync" : "async"}">
        </a>
      ` : ""}
      <div class="card-body">
        <div class="story-meta">
          <span class="meta-topic">${topicLabel(s.topic)}</span>
          <span class="meta-tone" data-tone="${esc(s.tone)}">${cap(s.tone)}</span>
        </div>
        <h3 class="card-title"><a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a></h3>
        <div class="card-foot">
          <span class="card-pub">${esc(s.publisher || s.source_id)}${ns > 1 ? ` · ${ns} outlets` : ""}</span>
          ${saveButton(s.id, state.saved.includes(s.id))}
        </div>
      </div>
    </article>
  `;
}

function wireRow(s) {
  const ns = s.n_sources || 1;
  return `
    <article class="wire-row">
      <div class="wire-main">
        <div class="story-meta">
          <span class="meta-topic">${topicLabel(s.topic)}</span>
          <span class="meta-tone" data-tone="${esc(s.tone)}">${cap(s.tone)}</span>
          ${s.blindspot ? `<span class="meta-blind">${cap(s.blindspot)} blindspot</span>` : ""}
        </div>
        <h3 class="wire-title"><a href="#story/${esc(s.id)}">${headlineFor(s, state.prefs.calm)}</a></h3>
        ${s.summary ? `<p class="story-excerpt">${cleanText(s.summary)}</p>` : ""}
        <div class="story-byline">
          <span>${esc(s.publisher || s.source_id)}</span>
          <span aria-hidden="true">/</span>
          <span>${fmtStamp(s.last_seen)}</span>
        </div>
      </div>
      <div class="wire-side">
        ${saveButton(s.id, state.saved.includes(s.id))}
        ${ns > 1 ? `<a class="story-cov-link" href="#story/${esc(s.id)}">${coverageBar(s.left_n, s.center_n, s.right_n, ns)}</a>` : ""}
      </div>
    </article>
  `;
}

function briefPromoCard() {
  return `
    <aside class="brief-promo" aria-label="Daily and weekly calm email briefs">
      <h2>Too tired to follow the news every day?</h2>
      <p>Skip the doomscroll. Pick a finite, calm briefing written from our balanced daily sample and delivered on your schedule.</p>
      <div class="cadence-list">
        <a class="cadence-item" href="#digest?cadence=daily">
          <strong>Daily 3-minute Brief</strong>
          <span>Top uplifting progress, 1 key world update, 1 blindspot.</span>
        </a>
        <a class="cadence-item" href="#digest?cadence=weekly">
          <strong>Sunday Weekly Catch-Up</strong>
          <span>The 5-minute digest of everything that actually mattered this week.</span>
        </a>
      </div>
      <div class="brief-promo-actions">
        <a class="pill-btn primary" href="#digest">Preview briefs</a>
        <a class="pill-btn" href="/digest.xml">${icon(icons.Bell, 15)} RSS</a>
      </div>
    </aside>
  `;
}

function relAgo(iso) {
  if (!iso) return "";
  const diffMin = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (diffMin < 2) return "Updated just now";
  if (diffMin < 60) return `Updated ${diffMin} min ago`;
  const hrs = Math.round(diffMin / 60);
  return `Updated ${hrs} hr ago`;
}

export async function renderEdition(page, p, stats, sources) {
  const compare = page === "coverage";
  const defaultMode = compare ? "compare" : (state.prefs.defaultMode || "balanced");
  const mode = p.get("mode") || defaultMode;
  const offset = Number(p.get("offset") || 0);
  const queryParams = {
    mode,
    offset,
    limit: 36,
    topic: p.get("topic") || "",
    tone: p.get("tone") || "",
    lean: p.get("lean") || "",
    source: p.get("source") || "",
    q: p.get("q") || "",
    sort: p.get("sort") || "edition",
    days: p.get("days") || "3650",
  };

  const [items, bright] = await Promise.all([
    fetchFeed(queryParams),
    fetchFeed({ mode: "uplifting", sort: "edition", limit: 24 }),
  ]);

  const muted = new Set(state.prefs.mutedTopics || []);
  const visible = p.get("topic") ? items : items.filter((s) => !muted.has(s.topic));
  const pageItems = visible.slice(0, 28);
  const hasMore = visible.length > 28;

  // Separate photo-backed stories for visual hero + symmetrical 3-col grid
  const isFirstPage = offset === 0 && !p.get("q");
  const withPhoto = pageItems.filter((s) => !!s.thumb_url);
  const hero = isFirstPage && withPhoto.length > 0 ? withPhoto[0] : (isFirstPage && pageItems[0] ? pageItems[0] : null);
  const used = new Set(hero ? [hero.id] : []);
  const availPhotos = withPhoto.filter((s) => !used.has(s.id));
  const gridCount = availPhotos.length >= 6 ? 6 : (availPhotos.length >= 3 ? 3 : availPhotos.length);
  const photoGrid = isFirstPage ? availPhotos.slice(0, gridCount) : [];
  photoGrid.forEach((s) => used.add(s.id));
  const wireList = pageItems.filter((s) => !used.has(s.id)).slice(0, 8);

  // Uplifting photo strip: exact 3 or 4 cards so zero empty grid slots
  const brightPhotos = bright.filter((s) => !used.has(s.id) && s.thumb_url);
  const brightCount = brightPhotos.length >= 4 ? 4 : (brightPhotos.length >= 3 ? 3 : brightPhotos.length);
  const brightStrip = brightPhotos.slice(0, brightCount);
  const brightFallback = brightStrip.length >= 3 ? brightStrip : bright.filter((s) => !used.has(s.id)).slice(0, 3);

  const modes = compare ? ["compare", "gaps"] : ["balanced", "uplifting", "solutions", "everything"];
  const activeTopic = p.get("topic") || "";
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

  const heading = compare
    ? "Blindspots & coverage"
    : activeTopic
      ? topicLabel(activeTopic)
      : mode === "uplifting"
        ? "Uplifting news"
        : mode === "solutions"
          ? "Solutions journalism"
          : "Morning edition";

  return `
    <section class="news-mast">
      <div class="news-mast-row">
        <div>
          <h1>${heading}</h1>
          <div class="dateline">${lastRun ? `${fmtDate(lastRun, true)} · ${relAgo(lastRun)} · Refreshes every 30 min` : "Daily edition · Refreshes every 30 min"}</div>
        </div>
        <div class="mast-controls">
          <div class="mood-dial" role="navigation" aria-label="Mood dial">
            ${modes.map((m) => `<a class="pill-btn ${mode === m ? "primary" : ""}" ${mode === m ? 'aria-current="true"' : ""} href="${esc(buildHref(page, p, { mode: m }))}">${MODE_LABELS[m]}</a>`).join("")}
          </div>
          <div class="mast-util">
            <button type="button" class="pill-btn" data-listen>${icon(icons.Headphones, 15)} Listen</button>
            <button type="button" class="pill-btn" data-filter aria-expanded="${filtersOpen}" aria-controls="filters">${icon(icons.SlidersHorizontal, 15)} Filters</button>
          </div>
        </div>
      </div>
    </section>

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
          <option value="edition" ${(p.get("sort") || "edition") === "edition" ? "selected" : ""}>Front page</option>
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

    ${compare ? `<p class="disclosure">Blindspots highlight stories covered by at least 4 sampled outlets where one side has zero articles and the opposite side holds at least half.</p>` : ""}

    ${pageItems.length === 0 ? emptyBlock : `
      ${hero ? `<section class="hero-section" aria-label="Lead story">${heroCard(hero)}</section>` : ""}

      ${photoGrid.length ? `
        <section class="grid-section" aria-label="Top stories">
          <div class="photo-grid">${photoGrid.map((s) => photoCard(s, false, true)).join("")}</div>
        </section>
      ` : ""}

      ${isFirstPage && mode !== "uplifting" && brightFallback.length ? `
        <section class="bright-band" aria-label="Good news worth your time">
          <div class="band-head">
            <h2>Good news worth your time</h2>
            <a class="text-btn" href="#edition?mode=uplifting">More uplifting ${icon(icons.ArrowRight, 14)}</a>
          </div>
          <div class="bright-grid cols-${brightFallback.length}">${brightFallback.map((s) => photoCard(s, true, true)).join("")}</div>
        </section>
      ` : ""}

      <section class="lower-band" aria-label="More headlines and curated briefs">
        <div class="wire-col">
          <h2 class="section-label">${isFirstPage ? "More from today's edition" : "Stories"}</h2>
          ${wireList.map(wireRow).join("")}
        </div>
        ${briefPromoCard()}
      </section>

      ${(offset > 0 || hasMore) ? `
        <nav class="pager" aria-label="Pagination">
          ${offset > 0 ? `<a class="pill-btn" href="${esc(buildHref(page, p, { offset: Math.max(0, offset - 28) }))}">Previous</a>` : "<span></span>"}
          ${hasMore ? `<a class="pill-btn" href="${esc(buildHref(page, p, { offset: offset + 28 }))}">More stories ${icon(icons.ArrowRight, 15)}</a>` : ""}
        </nav>
      ` : ""}

      <section class="edition-end" aria-label="End of edition">
        <div class="end-icon">${icon(icons.Check, 22)}</div>
        <div>
          <h2>You are caught up for today.</h2>
          <p>No infinite scroll. Close the tab and enjoy your day, or switch to the 5-minute Sunday digest if daily news feels exhausting.</p>
          <div class="end-actions">
            <a class="pill-btn primary" href="#digest?cadence=weekly">Sunday weekly brief</a>
            <a class="pill-btn" href="#reading">My reading diet</a>
          </div>
        </div>
      </section>
    `}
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
              ${["balanced", "uplifting", "solutions", "everything"].map((m) => `<option value="${m}" ${state.prefs.defaultMode === m ? "selected" : ""}>${MODE_LABELS[m]}</option>`).join("")}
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
