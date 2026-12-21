/* PosiNews v2 MV3 content script: 100% local WASM headline scoring, zero network calls. */
(() => {
  if (window.__posinewsLoaded) return;
  window.__posinewsLoaded = true;

  const SELECTOR = "h1, h2, h3, article a";
  let stats = { total: 0, uplifting: 0, neutral: 0, distressing: 0, loadedHigh: 0, clickbaitHigh: 0 };

  function softmaxProbs(logits, manifest) {
    const out = {};
    for (const [name, h] of Object.entries(manifest.heads)) {
      const z = Array.from(logits.slice(h.offset, h.offset + h.size));
      if (z.length === 1) z.unshift(0);
      const m = Math.max(...z);
      const exps = z.map((v) => Math.exp((v - m) / h.T));
      const sum = exps.reduce((a, b) => a + b, 0);
      out[name] = Object.fromEntries(h.labels.map((l, i) => [l, exps[i] / sum]));
    }
    return out;
  }

  async function loadLocalStudent() {
    const [manifest, wasmBytes] = await Promise.all([
      fetch(chrome.runtime.getURL("student_manifest.json")).then((r) => r.json()),
      fetch(chrome.runtime.getURL("student.wasm")).then((r) => r.arrayBuffer()),
    ]);
    const mod = await WebAssembly.instantiate(wasmBytes);
    const core = mod.instance.exports;
    const enc = new TextEncoder();

    return (text) => {
      const raw = enc.encode(text);
      const n = Math.min(raw.length, manifest.max_bytes);
      const buf = new Uint8Array(core.memory.buffer, core.pn_student_text_buf(), manifest.max_bytes);
      buf.set(raw.subarray(0, n));
      core.pn_student_run_buf(n);
      const logits = new Float32Array(core.memory.buffer, core.pn_student_output(), manifest.outputs);
      const p = softmaxProbs(logits, manifest);
      const tone = Object.entries(p.tone).sort((a, b) => b[1] - a[1])[0][0];
      return {
        tone,
        toneP: p.tone[tone],
        loaded: p.loaded.loaded ?? 0,
        clickbait: p.clickbait.yes ?? 0,
        constructive: p.constructive["1"] ?? 0,
        lean: (p.lean.right ?? 0) - (p.lean.left ?? 0),
      };
    };
  }

  function formatLabel(s) {
    const toneName = s.tone[0].toUpperCase() + s.tone.slice(1);
    const parts = [toneName];
    if (s.loaded >= 0.55) parts.push("Loaded");
    if (s.clickbait >= 0.65) parts.push("Clickbait");
    return parts.join(" / ");
  }

  async function run() {
    const cfg = await new Promise((resolve) =>
      chrome.storage?.local ? chrome.storage.local.get({ enabled: true }, resolve) : resolve({ enabled: true })
    );
    if (!cfg.enabled) return;

    const score = await loadLocalStudent();
    const seen = new Set();
    const nodes = Array.from(document.querySelectorAll(SELECTOR));
    stats = { total: 0, uplifting: 0, neutral: 0, distressing: 0, loadedHigh: 0, clickbaitHigh: 0 };

    for (const el of nodes) {
      if (el.dataset.pnScored) continue;
      if (el.closest(".pn-ext-badge")) continue;
      const text = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      if (text.length < 28 || text.length > 260) continue;
      if (seen.has(text)) continue;
      seen.add(text);

      el.dataset.pnScored = "1";
      const s = score(text);
      stats.total += 1;
      stats[s.tone] = (stats[s.tone] || 0) + 1;
      if (s.loaded >= 0.55) stats.loadedHigh += 1;
      if (s.clickbait >= 0.65) stats.clickbaitHigh += 1;

      const badge = document.createElement("span");
      badge.className = "pn-ext-badge";
      badge.tabIndex = 0;
      badge.dataset.tone = s.tone;
      if (s.loaded >= 0.55) badge.dataset.loaded = "high";
      badge.textContent = formatLabel(s);
      const tip =
        `Local estimate: ${s.tone} (${Math.round(s.toneP * 100)}%), ` +
        `loaded ${Math.round(s.loaded * 100)}%, clickbait ${Math.round(s.clickbait * 100)}%, ` +
        `constructive ${Math.round(s.constructive * 100)}%, lean ${s.lean >= 0 ? "+" : ""}${s.lean.toFixed(2)}. ` +
        `Scored on-device with PosiNews student WASM.`;
      badge.title = tip;
      badge.setAttribute("aria-label", tip);
      el.appendChild(badge);
    }
  }

  chrome.runtime?.onMessage?.addListener((msg, _sender, sendResponse) => {
    if (msg?.type === "pn:stats") {
      sendResponse(stats);
    } else if (msg?.type === "pn:toggle") {
      if (msg.enabled) {
        run();
      } else {
        document.querySelectorAll(".pn-ext-badge").forEach((b) => b.remove());
        document.querySelectorAll("[data-pn-scored]").forEach((e) => delete e.dataset.pnScored);
      }
      sendResponse({ ok: true });
    }
    return true;
  });

  run().catch((err) => console.debug("PosiNews extension:", err));
})();
