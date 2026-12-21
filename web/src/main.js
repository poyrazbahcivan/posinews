import { fetchStats, fetchSources, fetchDigest, postSuitability } from "./api.js";
import { state, persist, toggleSaved, recordBlindRating, clearAllLocalData, applyTheme } from "./state.js";
import { icon, icons, esc, cap, saveButton } from "./ui.js";
import { renderEdition, renderSaved } from "./views/edition.js";
import { renderStory } from "./views/story.js";
import { renderSources } from "./views/sources.js";
import { renderAnalyze, renderAnalyzeResult, renderBlind, advanceBlind, renderReading, renderClassroom, renderDigest } from "./views/tools.js";
import { renderResearch, renderMethods } from "./views/about.js";

const $ = (s) => document.querySelector(s);
const main = $("#main");
let stats = null;
let sources = [];
let backHash = "#edition";
let renderToken = 0;
let speaking = false;
let localMod = null;

function parseRoute() {
  const raw = location.hash.slice(1) || "edition";
  const [path, query] = raw.split("?");
  return [path, new URLSearchParams(query || "")];
}

function updateUtility() {
  const dark = document.documentElement.dataset.theme === "dark";
  $("#utility").innerHTML = `
    <button type="button" class="icon-btn" data-theme-toggle aria-label="${dark ? "Switch to light mode" : "Switch to dark mode"}">${icon(dark ? icons.Sun : icons.Moon, 19)}</button>
    <a class="icon-btn" href="#saved" aria-label="Saved stories and preferences">${icon(icons.Bookmark, 19)}</a>
    <button type="button" class="icon-btn menu-btn" data-menu aria-label="Menu" aria-expanded="false" aria-controls="nav">${icon(icons.Menu, 21)}</button>
  `;
}

async function ensureData() {
  if (!stats) {
    [stats, sources] = await Promise.all([fetchStats(), fetchSources()]);
  }
}

async function render() {
  const tok = ++renderToken;
  const [path, p] = parseRoute();
  if (path === "main") {
    main.focus();
    return;
  }
  if (speaking) {
    speechSynthesis?.cancel();
    speaking = false;
  }
  $("#nav")?.classList.remove("open");
  $("[data-menu]")?.setAttribute("aria-expanded", "false");

  const fullHash = "#" + path + (p.size ? "?" + p.toString() : "");
  const basePage = path.split("/")[0];
  let matched = false;
  for (const a of document.querySelectorAll("#nav a")) {
    a.removeAttribute("aria-current");
    if (a.getAttribute("href") === fullHash) {
      a.setAttribute("aria-current", "page");
      matched = true;
    }
  }
  if (!matched) {
    for (const a of document.querySelectorAll("#nav a")) {
      if (a.getAttribute("href") === `#${basePage}`) a.setAttribute("aria-current", "page");
    }
  }

  try {
    await ensureData();
    let html = "";
    if (basePage === "edition" || basePage === "coverage") {
      backHash = location.hash || "#edition";
      html = await renderEdition(basePage, p, stats, sources);
    } else if (basePage === "story") {
      const sid = path.split("/")[1] || "";
      html = await renderStory(sid, backHash);
    } else if (basePage === "sources") {
      html = await renderSources(sources, stats?.meta?.outlet_validation || {});
    } else if (basePage === "analyze") {
      html = await renderAnalyze();
    } else if (basePage === "blind") {
      html = await renderBlind();
    } else if (basePage === "reading") {
      html = await renderReading();
    } else if (basePage === "classroom") {
      html = await renderClassroom();
    } else if (basePage === "digest") {
      html = await renderDigest(p);
    } else if (basePage === "methods") {
      html = await renderMethods(stats);
    } else if (basePage === "research") {
      html = await renderResearch();
    } else if (basePage === "saved") {
      html = await renderSaved(stats);
    } else {
      html = await renderEdition("edition", p, stats, sources);
    }
    if (tok !== renderToken) return;
    main.innerHTML = html;
    const h1 = main.querySelector("h1")?.textContent?.trim() || "Reader";
    document.title = `${h1} | PosiNews`;
    window.scrollTo(0, 0);
    if (p.has("filters")) $("#filters input")?.focus();
  } catch (err) {
    if (tok !== renderToken) return;
    main.innerHTML = `
      <section class="empty-state">
        <h1>Page unavailable</h1>
        <p>${esc(err?.message || "Could not load data.")}</p>
        <a class="pill-btn primary" href="#edition">Return to edition</a>
      </section>
    `;
  }
}

async function runLocalAnalysis(mode) {
  const input = $("#analyze-input");
  const out = $("#analyze-output");
  if (!input || !out) return;
  const text = input.value.trim();
  if (!text) return;
  out.innerHTML = `<p class="muted">${mode === "full" ? "Loading local MiniLM int8 ONNX + heads.wasm (first run downloads ~23 MB)..." : "Running instant student WASM..."}</p>`;
  try {
    localMod ??= await import("/assets/local.js");
    const res = mode === "full" ? await localMod.analyzeFull(text) : await localMod.analyzeStudent(text);
    out.innerHTML = renderAnalyzeResult(text, res);
  } catch (err) {
    out.innerHTML = `<p class="error-text">Local inference failed: ${esc(err?.message || err)}</p>`;
  }
}

async function listenBrief() {
  if (!("speechSynthesis" in window)) {
    alert("Speech synthesis is not supported in this browser.");
    return;
  }
  if (speaking) {
    speechSynthesis.cancel();
    $("[data-listen]").textContent="Listen";
    speaking = false;
    return;
  }
  const btn=$("[data-listen]");
  const reset=()=>{speaking=false;btn.textContent="Listen"};
  const story=$(".story-hero h1");
  const text=story ? [story.textContent,document.querySelector("[data-sum-panel]:not([hidden])")?.textContent].filter(Boolean).join(". ") :
    Array.from(document.querySelectorAll(".hero-title, .photo-grid .card-title, .wire-title")).slice(0,6).map(h=>h.textContent).join(". ");
  const local=speechSynthesis.getVoices().find(v=>v.localService && /^en/i.test(v.lang));
  if(!local || !text.trim()){btn.textContent=local?"No headlines":"Local voice unavailable";return}
  const u=new SpeechSynthesisUtterance(text.trim());
  u.voice=local; u.onend=reset; u.onerror=reset;
  btn.textContent="Stop"; speaking=true;
  speechSynthesis.speak(u);
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;

  if (b.hasAttribute("data-theme-toggle")) {
    const isDark = document.documentElement.dataset.theme === "dark";
    state.prefs.theme = isDark ? "light" : "dark";
    persist("prefs");
    applyTheme();
    updateUtility();
    return;
  }
  if (b.hasAttribute("data-menu")) {
    const open = $("#nav").classList.toggle("open");
    b.setAttribute("aria-expanded", String(open));
    return;
  }
  if (b.hasAttribute("data-filter")) {
    const f = $("#filters");
    if (f) {
      f.hidden = !f.hidden;
      b.setAttribute("aria-expanded", String(!f.hidden));
      if (!f.hidden) f.querySelector("input")?.focus();
    }
    return;
  }
  if (b.dataset.save) {
    const id = b.dataset.save;
    const isSaved = toggleSaved(id);
    if (parseRoute()[0] === "saved") render();
    else b.outerHTML = saveButton(id, isSaved);
    return;
  }
  if (b.hasAttribute("data-listen")) {
    listenBrief();
    return;
  }
  if (b.hasAttribute("data-sum-tab")) {
    const target = b.dataset.sumTab;
    for (const btn of document.querySelectorAll("[data-sum-tab]")) {
      const active = btn.dataset.sumTab === target;
      btn.setAttribute("aria-selected", String(active));
      btn.classList.toggle("primary", active);
    }
    for (const panel of document.querySelectorAll("[data-sum-panel]")) {
      panel.hidden = panel.dataset.sumPanel !== target;
    }
    return;
  }
  if (b.hasAttribute("data-fill-sample")) {
    const inp = $("#analyze-input");
    if (inp) inp.value = "BREAKING: Lawmakers slam reckless spending bill as scientists unveil clean battery breakthrough";
    return;
  }
  if (b.hasAttribute("data-run-full")) {
    await runLocalAnalysis("full");
    return;
  }
  if (b.hasAttribute("data-blind-next")) {
    advanceBlind();
    render();
    return;
  }
  if (b.hasAttribute("data-export-blind")) {
    const blob = new Blob([JSON.stringify(state.blindRatings, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "posinews-blind-ratings.json";
    a.click();
    URL.revokeObjectURL(a.href);
    return;
  }
  if (b.hasAttribute("data-print")) {
    window.print();
    return;
  }
  if (b.hasAttribute("data-notify-optin")) {
    const st = $("#notify-status");
    if (!("Notification" in window)) {
      if (st) st.textContent = "Notifications are not supported in this browser.";
      return;
    }
    if (state.prefs.notify) {
      state.prefs.notify=false; persist("prefs"); b.textContent="Browser reminder";
      if(st) st.textContent="Daily reminder disabled.";
      return;
    }
    const perm = await Notification.requestPermission();
    state.prefs.notify = perm === "granted";
    if (state.prefs.notify) {
      b.textContent="Turn off reminder";
      state.prefs.lastReminder=new Date().toDateString();
    }
    persist("prefs");
    if (st) st.textContent = perm === "granted" ? "Local notifications enabled. Daily reminders trigger when this tab is open." : `Notification permission: ${perm}.`;
    return;
  }
  if (b.hasAttribute("data-clear-local")) {
    clearAllLocalData();
    applyTheme();
    updateUtility();
    render();
  }
});

document.addEventListener("submit", async (e) => {
  const f = e.target;
  if (f.id === "filters") {
    e.preventDefault();
    const data = new FormData(f);
    state.prefs.calm = data.has("calm");
    persist("prefs");
    const [page, current] = parseRoute();
    const params = new URLSearchParams();
    if(current.has("mode")) params.set("mode",current.get("mode"));
    for (const [k, v] of data.entries()) {
      if (k === "calm" || !v) continue;
      params.set(k, String(v));
    }
    const next = `#${page}${params.size ? "?" + params.toString() : ""}`;
    if(location.hash===next) render(); else location.hash=next;
    return;
  }
  if (f.id === "prefs-form") {
    e.preventDefault();
    const data = new FormData(f);
    state.prefs.defaultMode = String(data.get("defaultMode") || "balanced");
    state.prefs.theme = String(data.get("theme") || "auto");
    state.prefs.calm = data.has("calm");
    state.prefs.mutedTopics = data.getAll("mute").map(String);
    persist("prefs");
    applyTheme();
    updateUtility();
    render();
    return;
  }
  if (f.id === "analyze-form") {
    e.preventDefault();
    await runLocalAnalysis("student");
    return;
  }
  if (f.id === "blind-form") {
    e.preventDefault();
    const data = new FormData(f);
    const rec = {
      storyId: f.dataset.storyId,
      userTone: String(data.get("userTone")),
      userLoaded: String(data.get("userLoaded")),
      modelTone: f.dataset.modelTone,
      modelLoaded: Number(f.dataset.loaded || 0),
      publisher: f.dataset.publisher,
      ts: new Date().toISOString(),
    };
    recordBlindRating(rec);
    const rev = $("#blind-reveal");
    if (rev) {
      const agreed = rec.userTone === rec.modelTone;
      rev.innerHTML = `
        <div class="reveal-box">
          <p><strong>Publisher revealed:</strong> ${esc(rec.publisher)}</p>
          <p><strong>Your tone:</strong> ${cap(rec.userTone)} | <strong>Model tone:</strong> ${cap(rec.modelTone)} (${agreed ? "Match" : "Disagreement"})</p>
          <p><strong>Model loaded probability:</strong> <span class="mono">${Math.round(rec.modelLoaded * 100)}%</span></p>
          <button type="button" class="pill-btn primary" data-blind-next>Next headline</button>
        </div>
      `;
    }
    return;
  }
  if (f.id === "api-demo-form") {
    e.preventDefault();
    const out = $("#api-demo-out");
    const text = String(new FormData(f).get("text") || "").trim();
    if (!out || !text) return;
    out.textContent = "Computing suitability payload locally via student.wasm...";
    try {
      localMod ??= await import("/assets/local.js");
      const res = await localMod.analyzeStudent(text);
      const p = res.probs;
      const tone = Object.entries(p.tone || {}).sort((a, b) => b[1] - a[1])[0]?.[0] || "neutral";
      const impact = +((p.tone?.uplifting ?? 0) - (p.tone?.distressing ?? 0)).toFixed(4);
      const loaded = +(p.loaded?.loaded ?? 0).toFixed(4);
      const clickbait = +(p.clickbait?.yes ?? 0).toFixed(4);
      const constructive = +(p.constructive?.["1"] ?? 0).toFixed(4);
      const polarizing = +(p.polarizing?.["1"] ?? 0).toFixed(4);
      const penalty = loaded * 32 + clickbait * 28 + polarizing * 22 + Math.max(0, -impact) * 24;
      const bonus = constructive * 12 + Math.max(0, impact) * 8;
      const score = Math.round(Math.max(0, Math.min(100, 92 - penalty + bonus)));
      const flags = [];
      if (loaded >= 0.55) flags.push("loaded_language");
      if (clickbait >= 0.60) flags.push("clickbait_framing");
      if (polarizing >= 0.70) flags.push("polarizing_topic");
      const tier = score >= 75 ? "high_suitability" : score >= 50 ? "standard" : score >= 30 ? "caution" : "avoid_sensitivity";
      out.textContent = JSON.stringify({
        suitability_score: score,
        tier,
        flags,
        tone,
        impact,
        constructive,
        polarizing,
        loaded,
        clickbait,
        engine: `${res.engine} (on-device, zero server CPU)`,
        elapsed_ms: res.elapsed_ms,
        model_version: res.version,
        disclaimer: "Automated estimate computed in your browser; does not assess factual accuracy.",
      }, null, 2);
    } catch (err) {
      out.textContent = JSON.stringify({ error: String(err?.message || err) }, null, 2);
    }
  }
});

applyTheme();
updateUtility();
window.addEventListener("hashchange", render);
render();

// Opt-in only. Local calendar day, one reminder across tabs, no push service.
export async function remind(now = new Date()) {
  if (!state.prefs.notify || now.getHours() < 8 || !("Notification" in window) || Notification.permission !== "granted") return;
  const day=now.toDateString();
  try {
    const stored=JSON.parse(localStorage.getItem("pn_prefs") || "{}");
    if (!stored.notify || stored.lastReminder===day) return;
    const note = new Notification("Your PosiNews brief", {body:"Read today’s uplifting stories and solutions.", tag:"posinews-daily"});
    note.onclick=()=>{window.focus();location.hash="digest";note.close()};
    state.prefs.lastReminder=day;
    localStorage.setItem("pn_prefs",JSON.stringify({...stored,lastReminder:day}));
  } catch { /* Unsupported mobile notification constructor or restricted storage. */ }
}
setInterval(remind,60000);
remind();
