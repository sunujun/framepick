// node --test tests/test_proposal.cjs, with the Playwright setup used by browser.cjs.
// Uses synthetic OCR data only. No local server or user library required.
const test = require("node:test");
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
global.window = {};
require("../web/proposal.js");
const { makeProposal } = window;

test("mobile and desktop capture previews render currency values and safe headings", async () => {
  const browser = await chromium.launch({
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
  });
  try {
    const page = await browser.newPage();
    const network = [];
    page.on("request", (r) => network.push(r.url()));
    for (const width of [320, 390, 1080]) {
      await page.setViewportSize({ width, height: 720 });
      for (const currency of ["$12,930.50", "100,500,000원"]) {
        const regions = [
          { text: "Dashboard", x: 0.08, y: 0.05, h: 0.05 },
          { text: "Monthly revenue", x: 0.08, y: 0.16, h: 0.04 },
          ...Array.from({ length: 4 }, (_, i) => ({
            text: currency,
            x: 0.72,
            y: 0.25 + i * 0.11,
            h: 0.03,
          })),
        ];
        const html = makeProposal({
          title: "<script>bad()</script>",
          category: "대시보드",
          colors: ["#010203", "</style>"],
          report: { regions },
        });
        await page.setContent(html);
        assert.equal(await page.locator("script,img,iframe").count(), 0);
        assert.equal(await page.locator("h1").textContent(), "Dashboard");
        const labels = page.locator(".bar strong");
        assert.equal(await labels.count(), 4);
        assert.equal(
          await labels.evaluateAll((es) =>
            es.some((el) => el.scrollWidth > el.clientWidth + 1),
          ),
          false,
        );
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth),
          width,
        );
      }
    }
    assert.deepEqual(network, []);
  } finally {
    await browser.close();
  }
});
