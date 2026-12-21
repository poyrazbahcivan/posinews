import { chromium } from "playwright";
import http from "node:http";
import path from "node:path";
import { mkdtempSync, rmSync, existsSync } from "node:fs";
import os from "node:os";

const CHROME = "/home/pyro/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome";
const extPath = path.resolve("extension");
const userData = mkdtempSync(path.join(os.tmpdir(), "pn-ext-"));

const html = `<!doctype html><html><body>
  <h1>Scientists deploy solar desalination plant bringing clean water to 50,000 residents</h1>
  <h2>BREAKING: Lawmakers SLAM reckless spending bill in explosive showdown</h2>
  <article><a href="#">City library expands evening homework tutoring for middle school students</a></article>
</body></html>`;

const server = http.createServer((_req, res) => {
  res.writeHead(200, { "Content-Type": "text/html" });
  res.end(html);
});

await new Promise((r) => server.listen(0, "127.0.0.1", r));
const port = server.address().port;
const externalRequests = [];

let ctx;
try {
  ctx = await chromium.launchPersistentContext(userData, {
    headless: true,
    ...(existsSync(CHROME) ? { executablePath: CHROME } : {}),
    args: [
      `--disable-extensions-except=${extPath}`,
      `--load-extension=${extPath}`,
      "--headless=new",
    ],
  });
  const page = await ctx.newPage();
  page.on("request", (req) => {
    const u = req.url();
    if (u.startsWith("http") && !u.startsWith(`http://127.0.0.1:${port}`)) {
      externalRequests.push(u);
    }
  });
  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "networkidle" });
  await page.waitForSelector(".pn-ext-badge", { timeout: 10000 });
  const badges = await page.$$eval(".pn-ext-badge", (els) => els.map((e) => ({ text: e.textContent, tone: e.dataset.tone, tip: e.title })));
  console.log("Extension badges rendered:", JSON.stringify(badges, null, 2));
  if (badges.length < 3) throw new Error(`Expected 3 badges, got ${badges.length}`);
  if (externalRequests.length > 0) throw new Error(`External requests detected: ${externalRequests.join(", ")}`);
  console.log("EXTENSION TEST PASSED (zero external requests).");
} finally {
  if (ctx) await ctx.close();
  server.close();
  rmSync(userData, { recursive: true, force: true });
}
