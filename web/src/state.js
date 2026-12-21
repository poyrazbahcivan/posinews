// Strictly on-device state (localStorage). Zero data leaves the browser.

function loadJson(key, fallback) {
  try {
    const raw = localStorage.getItem("pn_" + key);
    return raw == null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function saveJson(key, val) {
  try {
    localStorage.setItem("pn_" + key, JSON.stringify(val));
  } catch {
    // Ignore storage quota errors silently in restricted contexts.
  }
}

export const state = {
  saved: loadJson("saved", []),
  history: loadJson("history", []),
  blindRatings: loadJson("blind", []),
  prefs: loadJson("prefs", {
    calm: true,
    defaultMode: "balanced",
    mutedTopics: [],
    theme: "auto",
    notify: false,
  }),
};

export function persist(key) {
  saveJson(key, state[key]);
}

export function toggleSaved(id) {
  if (state.saved.includes(id)) {
    state.saved = state.saved.filter((x) => x !== id);
  } else {
    state.saved = [id, ...state.saved].slice(0, 150);
  }
  persist("saved");
  return state.saved.includes(id);
}

export function recordRead(story) {
  if (!story?.id) return;
  const entry = {
    id: story.id,
    title: story.original || story.title,
    topic: story.topic || "other",
    tone: story.tone || "neutral",
    loaded: Number(story.loaded || 0),
    clickbait: Number(story.clickbait || 0),
    left_n: Number(story.left_n ?? story.coverage?.left ?? 0),
    center_n: Number(story.center_n ?? story.coverage?.center ?? 0),
    right_n: Number(story.right_n ?? story.coverage?.right ?? 0),
    publisher: story.publisher || "",
    ts: new Date().toISOString(),
  };
  state.history = [entry, ...state.history.filter((h) => h.id !== story.id)].slice(0, 250);
  persist("history");
}

export function recordBlindRating(item) {
  state.blindRatings = [item, ...state.blindRatings].slice(0, 200);
  persist("blind");
}

export function clearAllLocalData() {
  state.saved = [];
  state.history = [];
  state.blindRatings = [];
  state.prefs = { calm: true, defaultMode: "balanced", mutedTopics: [], theme: "auto", notify: false };
  for (const k of ["saved", "history", "blind", "prefs"]) {
    try { localStorage.removeItem("pn_" + k); } catch { /* noop */ }
  }
}

export function applyTheme() {
  const pref = state.prefs.theme || "auto";
  const dark =
    pref === "dark" ||
    (pref === "auto" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  return dark;
}
