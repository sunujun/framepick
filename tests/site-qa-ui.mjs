import test from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { readFile } from "node:fs/promises";

// One explicit detection which Qwen missed, one detection shared by both,
// one normal sample with an AI false alarm. No backend or model required.
test("QA scope changes totals, alerts, check details and shareable selection together", async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 360, height: 780 } });
  const verdict = defect => ({ defect, ms: 10 });
  const score = (tp, fp) => ({ tp, fp, tn: 1-fp, fn: 2-tp, recall: tp*50, fpr: fp*100, total_ms: 30 });
  const report = {
    id: "demo", status: "complete", title: "Fold", mode: "fold", created: new Date().toISOString(),
    model: "Qwen", summary: {
      playwright: score(2,0), hybrid: score(2,1), generic: score(0,0), assisted: score(1,1),
    },
    cases: [0,1,2].map(i => ({
      id: String(i+1), scenario: "s"+i, version: "test", title: "검사 "+(i+1), goal: "sample",
      viewport: { width: 390, height: 844 }, steps: [], before: "/preview", after: "/preview",
      checks: [{label:"오류",source:"common",passed:true},{label:"위치",source:"scenario",passed:i===2}],
      truth: i!==2, ai: {...verdict(i!==0), reason: "raw output"}, generic: verdict(false),
      playwright: verdict(i!==2), assisted: verdict(i!==0), hybrid: verdict(true),
    })),
  };
  await page.route("**/*", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/qa") return route.fulfill({json:{runs:[report],ready:true,fold_ready:true}});
    if (path === "/api/qa/demo") return route.fulfill({json:report});
    if (["/qa.html","/qa.js","/qa.css","/choices.js","/style.css"].includes(path))
      return route.fulfill({body:await readFile(new URL("../web"+path,import.meta.url)),
        contentType:path.endsWith(".js")?"application/javascript":path.endsWith(".css")?"text/css":"text/html"});
    return route.fulfill({status:204});
  });
  await page.goto("http://localhost:4699/qa.html?run=demo&case=1");
  await page.waitForSelector("#inspection .methods");
  const content = selector => page.locator(selector).innerText();
  assert.match(await content("#metrics"), /2 \/ 2/);
  assert.match(await content("#inspection .explanation h4"), /미탐/);
  await page.locator('[data-scope="common"]').click({ timeout: 2000 });
  assert.match(await content("#metrics"), /0 \/ 2/);
  assert.match(await content("#metrics"), /1 \/ 2/);
  assert.match(await content("#inspection .methods"), /미탐/);
  assert.equal(await page.locator(".checks li").count(),1);
  assert.match(await content('[data-filter="miss"]'),/1/);
  assert.match(await content('[data-filter="added"]'),/2/);
  await page.locator('[data-filter="added"]').click();
  assert.equal(await page.locator("[data-row]").count(),2);
  assert.match(await content("#case-title"),/검사 2/);
  await page.reload();
  await page.waitForSelector("#inspection .methods");
  assert.equal(await page.locator('[data-scope="common"]').getAttribute("aria-pressed"),"true");
  assert.match(await content("#case-title"),/검사 2/);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  await page.locator('[data-scope="full"]').click();
  assert.match(await content('[data-filter="miss"]'),/0/);
  assert.equal(await page.locator(".checks li").count(),2);
});
