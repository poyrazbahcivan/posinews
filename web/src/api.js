// Dual-source API client: prefers live FastAPI /v1/*, falls back transparently to static /data/*.json.

let staticCache = null;

async function tryFetchJson(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error(`${r.status} ${url}`);
  return r.json();
}

async function loadStatic() {
  if (staticCache) return staticCache;
  const [edition, sources, meta] = await Promise.all([
    tryFetchJson("/data/edition.json"),
    tryFetchJson("/data/sources.json"),
    tryFetchJson("/data/meta.json"),
  ]);
  staticCache = { edition, sources, meta };
  return staticCache;
}

export async function fetchStats() {
  try {
    return await tryFetchJson("/v1/stats");
  } catch {
    const { edition, meta } = await loadStatic();
    return {
      totals: edition.stats,
      runs: [{ finished_at: edition.generated_at, model_version: edition.model_version }],
      meta,
      leanMinN: meta.lean_min_n,
      threshold: meta.story_sim,
      topics: meta.topics || [],
    };
  }
}

export async function fetchSources() {
  try {
    return await tryFetchJson("/v1/sources");
  } catch {
    const { sources } = await loadStatic();
    return sources;
  }
}

export async function fetchFeed(params) {
  const qs = new URLSearchParams(params);
  try {
    return await tryFetchJson("/v1/stories?" + qs.toString());
  } catch {
    const { edition } = await loadStatic();
    let list = edition.stories.slice();
    const mode = params.mode || "balanced";
    const ids = params.ids ? new Set(params.ids.split(",")) : null;
    if (ids) list = list.filter((s) => ids.has(s.id));
    if (params.mute && !params.topic && !ids) list = list.filter(s => !params.mute.split(",").includes(s.topic));
    if (params.days && list.length && !ids) {
      const cutoff = Math.max(...list.map(s => Date.parse(s.last_seen))) - Number(params.days)*86400000;
      list = list.filter(s => Date.parse(s.last_seen) >= cutoff);
    }
    if (params.sort === "latest") list.sort((a,b)=>b.last_seen.localeCompare(a.last_seen));
    if (params.sort === "coverage") list.sort((a,b)=>b.n_sources-a.n_sources);
    if (params.topic) list = list.filter((s) => s.topic === params.topic);
    if (params.tone) list = list.filter((s) => s.tone === params.tone);
    if (params.source) list = list.filter((s) => s.articles.some((a) => a.source_id === params.source));
    if (params.lean) list = list.filter((s) => (s.coverage?.[params.lean] || 0) > 0);
    if (params.q) {
      const q = params.q.toLowerCase();
      list = list.filter((s) => (s.title + " " + s.brief).toLowerCase().includes(q));
    }
    if (mode === "uplifting") list = list.filter((s) => s.tone === "uplifting" && s.loaded < 0.55 && s.clickbait < 0.65);
    if (mode === "balanced") list = list.filter((s) => s.impact > -0.65 && s.polarizing < 0.85 && s.loaded < 0.6 && s.clickbait < 0.7);
    if (mode === "solutions") list = list.filter((s) => s.constructive >= 0.5);
    if (mode === "gaps") list = list.filter((s) => s.blindspot != null);
    if (mode === "compare") list = list.filter((s) => s.n_sources >= 2);
    const offset = Number(params.offset || 0);
    const limit = Number(params.limit || 12);
    return list.slice(offset, offset + limit).map((s) => ({
      ...s,
      original: s.title,
      left_n: s.coverage?.left || 0,
      center_n: s.coverage?.center || 0,
      right_n: s.coverage?.right || 0,
    }));
  }
}

export async function fetchStory(id) {
  try {
    return await tryFetchJson(`/v1/story/${encodeURIComponent(id)}`);
  } catch {
    const { edition } = await loadStatic();
    const s = edition.stories.find((x) => x.id === id);
    if (!s) throw new Error("Story not found");
    return {
      ...s,
      original: s.title,
      left_n: s.coverage?.left || 0,
      center_n: s.coverage?.center || 0,
      right_n: s.coverage?.right || 0,
    };
  }
}

export async function fetchDigest(mode = "uplifting") {
  try {
    return await tryFetchJson(`/v1/digest?mode=${encodeURIComponent(mode)}`);
  } catch {
    const { edition } = await loadStatic();
    const byId = Object.fromEntries(edition.stories.map((s) => [s.id, s]));
    const ids = edition.digest?.[mode] || edition.digest?.uplifting || [];
    return ids.map((id) => byId[id]).filter(Boolean).map((s) => ({ ...s, original: s.title }));
  }
}

export async function postSuitability(text) {
  return tryFetchJson("/v1/suitability", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}
