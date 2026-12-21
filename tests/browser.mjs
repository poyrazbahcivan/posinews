import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import { mkdirSync, existsSync } from "node:fs";

const CHROME = "/home/pyro/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome";
const BASE = process.env.BASE_URL || "http://127.0.0.1:8765";
const OUT = ".impeccable/review";
mkdirSync(OUT, { recursive: true });

const errors = [];
const consoleErrors = [];
const browser = await chromium.launch({ headless: true, ...(existsSync(CHROME) ? { executablePath: CHROME } : {}) });

try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text()); });

  // Desktop: Edition (light)
  await page.goto(BASE + "/#edition", { waitUntil: "networkidle" });
  await page.waitForSelector(".hero-card img", { timeout: 10000 });
  await page.waitForTimeout(500);
  const imgStats = await page.$$eval("img", (els) => els.map((e) => e.complete && e.naturalWidth > 0));
  const loadedImgs = imgStats.filter(Boolean).length;
  console.log(`Front-page photos loaded: ${loadedImgs}/${imgStats.length}`);
  if (loadedImgs < 4 || loadedImgs !== imgStats.length) throw new Error(`Expected all front-page photos loaded (>=4), got ${loadedImgs}/${imgStats.length}`);
  const ov1 = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
  if (!ov1) throw new Error("Desktop horizontal overflow on #edition");
  await page.screenshot({ path: `${OUT}/desktop-edition.png`, fullPage: true });

  // Axe check on main edition
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  const badAxe = axe.violations.filter((v) => ["critical", "serious"].includes(v.impact));
  console.log("Axe #edition violations (critical/serious):", badAxe.length);
  if (badAxe.length) console.log(JSON.stringify(badAxe.map((v) => ({ id: v.id, help: v.help, nodes: v.nodes.length })), null, 2));

  // Mood dial switch
  await page.click('.mood-dial a:has-text("Uplifting")');
  await page.waitForTimeout(400);
  await page.click('.mood-dial a:has-text("Balanced")');
  await page.waitForTimeout(400);

  // Dark mode screenshot
  await page.click("[data-theme-toggle]");
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${OUT}/desktop-dark.png`, fullPage: false });
  await page.click("[data-theme-toggle]");

  // Story view + summary tabs + why-this-score
  await page.click(".hero-title a");
  await page.waitForSelector(".summary-panel", { timeout: 10000 });
  await page.click('[data-sum-tab="key"]');
  await page.click(".why-box summary");
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${OUT}/desktop-story.png`, fullPage: true });

  // Sources view (two-axis SVG map + 39-outlet table)
  await page.goto(BASE + "/#sources", { waitUntil: "networkidle" });
  await page.waitForSelector(".source-svg", { timeout: 10000 });
  await page.screenshot({ path: `${OUT}/desktop-sources.png`, fullPage: true });

  // Coverage / Blindspots
  await page.goto(BASE + "/#coverage", { waitUntil: "networkidle" });
  await page.waitForSelector(".news-mast", { timeout: 10000 });

  // Analyze view (real Student WASM + real encoder ONNX + Heads WASM run)
  await page.goto(BASE + "/#analyze", { waitUntil: "networkidle" });
  await page.click("[data-fill-sample]");
  await page.click('#analyze-form button[type="submit"]');
  await page.waitForSelector(".result-card", { timeout: 15000 });
  const stuText = await page.textContent(".result-meta");
  console.log("Student WASM ran:", stuText?.trim());
  await page.click("[data-run-full]");
  await page.waitForFunction(() => document.querySelector(".result-meta")?.textContent?.includes("-int8+heads-wasm"), { timeout: 45000 });
  const fullText = await page.textContent(".result-meta");
  console.log("Full ONNX+WASM ran:", fullText?.trim());
  await page.screenshot({ path: `${OUT}/desktop-analyze.png`, fullPage: true });

  // Blind rating game
  await page.goto(BASE + "/#blind", { waitUntil: "networkidle" });
  await page.waitForSelector("#blind-form", { timeout: 10000 });
  await page.check('input[name="userTone"][value="neutral"]');
  await page.check('input[name="userLoaded"][value="no"]');
  await page.click('#blind-form button[type="submit"]');
  await page.waitForSelector(".reveal-box", { timeout: 5000 });

  // Reading diet, Classroom, Digest, Research, Methods, Saved
  for (const route of ["reading", "classroom", "digest", "research", "methods", "saved"]) {
    await page.goto(`${BASE}/#${route}`, { waitUntil: "networkidle" });
    await page.waitForSelector("h1", { timeout: 10000 });
    const ok = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
    if (!ok) throw new Error(`Desktop horizontal overflow on #${route}`);
  }
  await page.goto(BASE + "/#methods", { waitUntil: "networkidle" });
  await page.waitForSelector(".data-table", { timeout: 10000 });
  await page.screenshot({ path: `${OUT}/desktop-methods.png`, fullPage: true });

  // Mobile 390x844
  const mctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mp = await mctx.newPage();
  mp.on("pageerror", (e) => errors.push("mobile: " + e.message));
  mp.on("console", (m) => { if (m.type() === "error") consoleErrors.push("mobile: " + m.text()); });

  await mp.goto(BASE + "/#edition", { waitUntil: "networkidle" });
  await mp.waitForSelector(".hero-card img", { timeout: 10000 });
  const mov = await mp.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
  if (!mov) throw new Error("Mobile horizontal overflow on #edition");
  await mp.screenshot({ path: `${OUT}/mobile-edition.png`, fullPage: true });

  await mp.click(".hero-title a");
  await mp.waitForSelector(".summary-panel", { timeout: 10000 });
  const mov2 = await mp.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
  if (!mov2) throw new Error("Mobile horizontal overflow on #story");
  await mp.screenshot({ path: `${OUT}/mobile-story.png`, fullPage: true });

  if (errors.length) throw new Error("Page errors: " + errors.join("; "));
  if (consoleErrors.length) throw new Error("Console errors: " + consoleErrors.join("; "));
  if (badAxe.length) throw new Error("Critical/serious axe violations found");
  console.log("ALL BROWSER CHECKS PASSED.");
} finally {
  await browser.close();
}
