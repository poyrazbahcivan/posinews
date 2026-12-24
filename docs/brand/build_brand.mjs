// Builds the README banner (light + dark), the GitHub social preview, product screenshots
// and the analyze demo frames from the locally running site.
//   node docs/brand/build_brand.mjs [http://127.0.0.1:8765]
// Then: python docs/brand/make_gif.py
import { chromium } from "playwright";
import { mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "..");
const BASE = process.argv[2] || "http://127.0.0.1:8765";
const OUT = join(ROOT, "docs", "img");
const FRAMES = join(HERE, "frames");
mkdirSync(OUT, { recursive: true });
mkdirSync(FRAMES, { recursive: true });

const browser = await chromium.launch({
  executablePath: process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`,
});

async function shot(scheme, hash, w, h, file, full = false) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, colorScheme: scheme });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/${hash}`, { waitUntil: "networkidle" });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForTimeout(400);
  await p.screenshot({ path: join(OUT, file), fullPage: full });
  await ctx.close();
}

// Panel screenshots, both themes. Only PosiNews's own panels: no publisher photos.
async function panel(scheme, hash, heading, file, maxH = 0, sel = "section") {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 2, colorScheme: scheme });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/${hash}`, { waitUntil: "networkidle" });
  await p.evaluate(() => document.fonts.ready);
  const el = p.locator(sel, { has: p.locator("h2", { hasText: heading }) }).last();
  await el.scrollIntoViewIfNeeded();
  await p.waitForTimeout(300);
  const box = await el.boundingBox();
  const sy = await p.evaluate(() => window.scrollY);
  const pad = 1;
  const clip = { x: box.x - pad, y: box.y + sy - pad, width: box.width + 2 * pad, height: (maxH ? Math.min(box.height, maxH) : box.height) + 2 * pad };
  await p.screenshot({ path: join(OUT, file), clip, fullPage: true });
  await ctx.close();
}
const STORY = process.env.STORY || "";
for (const s of ["light", "dark"]) {
  await panel(s, "#sources", "Direction versus temperature", `map-${s}.png`);
  await panel(s, "#sources", "Measured lean of general news desks", `forest-${s}.png`);
  await panel(s, "#methods", "How well each model does", `results-${s}.png`);
  if (STORY) await panel(s, `#story/${STORY}`, "Side-by-side perspective headlines", `sides-${s}.png`, 640, "section.outlets-section, section.panel");
}

// Banner and social preview, rendered from docs/brand/banner.html
const tpl = readFileSync(join(HERE, "banner.html"), "utf8");
const fontUrl = "file://" + join(ROOT, "node_modules/@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2");
for (const [kind, w, h] of [["banner", 1280, 400], ["social", 1280, 640]]) {
  for (const s of ["light", "dark"]) {
    const html = tpl.replaceAll("{{FONT}}", fontUrl).replaceAll("{{KIND}}", kind).replaceAll("{{THEME}}", s)
      .replaceAll("{{SHOT}}", "file://" + join(OUT, `map-${s}.png`));
    const f = join(HERE, `_render-${kind}-${s}.html`);
    writeFileSync(f, html);
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: kind === "banner" ? 2 : 1 });
    const p = await ctx.newPage();
    await p.goto("file://" + f, { waitUntil: "load" });
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: join(OUT, `${kind}-${s}.png`) });
    await ctx.close();
  }
}

// Analyze demo frames (light theme, 1000x640 viewport)
{
  const ctx = await browser.newContext({ viewport: { width: 1000, height: 660 }, deviceScaleFactor: 1, colorScheme: "light" });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/#analyze`, { waitUntil: "networkidle" });
  await p.evaluate(() => document.fonts.ready);
  let n = 0;
  const frame = async (hold = 1) => { await p.screenshot({ path: join(FRAMES, `f${String(n++).padStart(3, "0")}-${hold}.png`) }); };
  await frame(8);
  const text = "Scientists restore wetland that shelters 40 bird species after decade of work";
  await p.click("#analyze-input");
  for (let i = 0; i < text.length; i += 3) {
    await p.type("#analyze-input", text.slice(i, i + 3), { delay: 0 });
    await frame(1);
  }
  await frame(6);
  await p.click("[data-run-full]");
  await p.waitForFunction(() => document.querySelector(".result-meta")?.textContent?.includes("-int8+heads-wasm"), { timeout: 60000 });
  await p.waitForTimeout(300);
  await frame(10);
  await p.evaluate(() => document.querySelector(".result-card").scrollIntoView({ block: "center" }));
  await p.waitForTimeout(300);
  await frame(40);
  await ctx.close();
}

await browser.close();
console.log("brand assets written to docs/img and docs/brand/frames");
