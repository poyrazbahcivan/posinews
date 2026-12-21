import {
  createElement, Bookmark, BookmarkCheck, ArrowRight, ArrowUpRight,
  ChevronLeft, Headphones, Pause, Search, SlidersHorizontal, Sun, Moon,
  Menu, X, Download, Printer, ShieldCheck, Check, Bell, Sparkles, BookOpen,
} from "lucide";

export const icons = {
  Bookmark, BookmarkCheck, ArrowRight, ArrowUpRight, ChevronLeft,
  Headphones, Pause, Search, SlidersHorizontal, Sun, Moon, Menu, X,
  Download, Printer, ShieldCheck, Check, Bell, Sparkles, BookOpen,
};

export function icon(i, size = 18) {
  return createElement(i, { width: size, height: size, "stroke-width": 1.8, "aria-hidden": "true" }).outerHTML;
}

export function esc(x) {
  return String(x ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

export function cleanText(t) {
  // Never propagate em dashes from external RSS titles into rendered UI copy.
  return esc(String(t ?? "").replaceAll("—", ", ").replaceAll("–", "-"));
}

export function cap(t) {
  if (!t) return "";
  const s = String(t).replaceAll("_", " ");
  return s[0].toUpperCase() + s.slice(1);
}

const TOPIC_MAP = {
  science_tech: "Science & tech",
  crime_justice: "Justice",
  us_politics: "Politics",
  politics: "Politics",
  world: "World",
  economy_business: "Business",
  business: "Business",
  environment_climate: "Climate",
  environment: "Climate",
  health: "Health",
  culture_media: "Culture",
  culture: "Culture",
  sports: "Sports",
  other: "General",
};

export function topicLabel(t) {
  if (!t) return "All topics";
  return TOPIC_MAP[t] || cap(t);
}

export function pct(v) {
  return v == null || Number.isNaN(Number(v)) ? "N/A" : Math.round(Number(v) * 100) + "%";
}

export function fmtDate(d, long = false) {
  if (!d) return "Unknown date";
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return String(d).slice(0, 10);
  return dt.toLocaleDateString("en-US", long
    ? { weekday: "long", month: "long", day: "numeric", year: "numeric" }
    : { month: "short", day: "numeric" });
}

export function fmtStamp(d) {
  if (!d) return "";
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return String(d).slice(0, 16);
  return `${fmtDate(d)} · ${dt.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}`;
}

export function highlightLoaded(text, terms) {
  const safe = String(text ?? "").replaceAll("—", ", ").replaceAll("–", "-");
  if (!terms || !terms.length) return esc(safe);
  const set = new Set(terms.map((t) => t.toLowerCase()));
  return safe.split(/(\b[A-Za-z][A-Za-z'\-]+\b)/).map((part) => {
    if (set.has(part.toLowerCase())) {
      return `<mark class="loaded-mark">${esc(part)}</mark>`;
    }
    return esc(part);
  }).join("");
}

export function coverageBar(l, c, r, totalSources = 0) {
  const L = Number(l || 0), C = Number(c || 0), R = Number(r || 0);
  const rated = L + C + R;
  const U = Math.max(0, Number(totalSources || rated) - rated);
  const label = `Left ${L}, Center ${C}, Right ${R}${U ? `, Unrated ${U}` : ""}`;
  return `
    <div class="cov-wrap" role="img" aria-label="${label}">
      <div class="cov-bar">
        ${L ? `<span class="seg-l" style="flex:${L}"></span>` : ""}
        ${C ? `<span class="seg-c" style="flex:${C}"></span>` : ""}
        ${R ? `<span class="seg-r" style="flex:${R}"></span>` : ""}
        ${U ? `<span class="seg-u" style="flex:${U}"></span>` : ""}
      </div>
      <div class="cov-nums"><span>L ${L}</span><span>C ${C}</span><span>R ${R}</span></div>
    </div>
  `;
}

export function saveButton(id, isSaved) {
  return `<button type="button" class="icon-btn" data-save="${esc(id)}" aria-pressed="${isSaved}" aria-label="${isSaved ? "Remove saved story" : "Save story"}">${icon(isSaved ? icons.BookmarkCheck : icons.Bookmark, 19)}</button>`;
}

export function headlineFor(story, useCalm) {
  const raw = useCalm && story.calm_title ? story.calm_title : (story.original || story.title);
  return cleanText(raw);
}

export function safeExternalUrl(u) {
  if (typeof u === "string" && (u.startsWith("https://") || u.startsWith("http://"))) return esc(u);
  return "#";
}
