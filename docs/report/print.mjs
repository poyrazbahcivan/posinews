// Print an HTML file to PDF with headless Chromium (Playwright).
import { chromium } from "playwright";
const [src, out] = process.argv.slice(2);
const browser = await chromium.launch({
  executablePath: process.env.CHROME || `${process.env.HOME}/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome`,
});
const page = await browser.newPage();
await page.goto("file://" + src, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
await page.pdf({ path: out, format: "Letter", printBackground: true, preferCSSPageSize: true,
  displayHeaderFooter: true, headerTemplate: "<span></span>",
  footerTemplate: '<div style="font-size:7px;color:#4a544e;width:100%;text-align:center;font-family:sans-serif">PosiNews technical report · <span class="pageNumber"></span> / <span class="totalPages"></span></div>' });
await browser.close();
