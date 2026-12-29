import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";

function sampleReport() {
  const score = (tp, fp, total_ms) => ({
    tp,
    fp,
    tn: 1 - fp,
    fn: 2 - tp,
    recall: tp * 50,
    fpr: fp * 100,
    total_ms,
  });
  const verdict = (defect) => ({ defect, ms: 100 });
  const probe = (i) => ({
    kind: i === 0 ? "input-stable" : i === 1 ? "scroll" : "unknown",
    reason: "좌표 변화 <b>20px</b>",
    defect: [true, false, null][i],
    ms: 12,
    plan_ms: 250,
  });
  return {
    id: "latest",
    title: "Fold",
    status: "complete",
    mode: "fold",
    model: "Qwen",
    created: new Date().toISOString(),
    summary: {
      generic: score(0, 0, 100),
      playwright: score(2, 0, 250),
      assisted: score(0, 1, 4000),
      hybrid: score(2, 1, 4150),
      explored: score(1, 0, 2550),
      verified: score(2, 0, 2700),
      load_ms: 100,
      elapsed_ms: 5800,
    },
    regression: {
      generated: 2,
      ms: 3000,
      results: [
        {
          scenario: "action0",
          kind: "input-stable",
          before: "fail",
          after: "pass",
          before_ms: 300,
          after_ms: 350,
        },
        {
          scenario: "action1",
          kind: "scroll",
          before: "error",
          after: "pass",
          before_ms: 900,
          after_ms: 850,
        },
      ],
    },
    cases: [0, 1, 2].map((i) => ({
      id: String(i + 1),
      title: "사례 " + i,
      scenario: "action" + i,
      goal: "목표",
      steps: ["클릭"],
      engine: "chromium",
      viewport: { width: 390, height: 844 },
      version: "test",
      before: "/photo",
      after: "/photo",
      checks: [
        { label: "오류", source: "common", passed: true },
        { label: "화면", source: "scenario", passed: i === 1 },
      ],
      truth: i !== 1,
      ai: { ...verdict(i === 1), reason: "기존 모델 응답" },
      probe: probe(i),
      generic: verdict(false),
      playwright: verdict(i !== 1),
      assisted: verdict(i === 1),
      hybrid: verdict(true),
      explored: verdict(i === 0),
      verified: verdict(i !== 1),
    })),
  };
}

async function setup(t, report) {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 320, height: 764 } });
  page.setDefaultTimeout(8000);
  const posted = [],
    errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  t.after(() => assert.deepEqual(errors, []));
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/api/qa") {
      if (route.request().method() === "POST") {
        posted.push(route.request().postDataJSON());
        return route.fulfill({ json: { id: report.id } });
      }
      return route.fulfill({
        json: { ready: true, fold_ready: true, runs: [report], model: "Qwen" },
      });
    }
    if (url.pathname === "/api/qa/" + report.id)
      return route.fulfill({ json: report });
    if (
      /^\/(?:qa\.(?:js|css|html)|style\.css|choices\.js|line\.svg|kr\.woff2)$/.test(
        url.pathname,
      )
    )
      return route.fulfill({
        path: new URL("../web" + url.pathname, import.meta.url).pathname,
      });
    return route.fulfill({ status: 204 });
  });
  await page.goto("http://localhost:4699/qa.html?run=latest");
  await page.waitForSelector("#inspection .methods");
  return { page, posted };
}

test("exploration compares prior AI with verified decisions, preserving scope, uncertainty and replay failures", async (t) => {
  const { page } = await setup(t, sampleReport());
  const content = (selector) => page.locator(selector).innerText();
  assert.equal(
    await page.locator('[data-scope="common"]').getAttribute("aria-pressed"),
    "true",
  );
  assert.match(await content("#metrics"), /기존 AI/);
  assert.match(await content("#metrics"), /AI \+ DOM/);
  assert.match(await content("#metrics"), /2.55초/);
  assert.match(await content("#metrics"), /4.00초/);
  assert.match(await content("#inspection .methods"), /미탐/);
  assert.match(await content("#inspection .methods"), /결함 탐지/);
  assert.match(await content("#inspection .probe"), /좌표 변화 <b>20px<\/b>/);
  assert.match(await content("#regression"), /1\s*\/\s*2/);
  assert.equal(
    await page.locator("#download-tests").getAttribute("href"),
    "/api/qa/latest/regression.mjs",
  );
  await page.click("#regression summary");
  assert.match(await content("#regression"), /실행 오류/);
  assert.match(await content("#regression"), /node --test regression.mjs/);
  await page.locator("#regression [data-replay-case]").nth(1).click();
  assert.match(await content("#case-title"), /사례 1/);
  await page.click("#criteria summary");
  assert.match(await content("#criteria"), /Playwright/);
  assert.match(await content("#criteria"), /100ms/);
  for (const width of [320, 390, 1365]) {
    await page.setViewportSize({ width, height: 870 });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      ),
      0,
    );
  }
  await page.click('[data-filter="added"]');
  assert.equal(await page.locator("[data-row]").count(), 1);
  assert.match(await content("#case-title"), /사례 0/);
  await page.click('[data-filter="removed"]');
  assert.match(await content("#case-title"), /사례 1/);
  await page.click('[data-filter="miss"]');
  assert.match(await content("#inspection .probe"), /보류/);
  await page.click('[data-scope="full"]');
  assert.equal(new URL(page.url()).searchParams.get("scope"), "full");
  await page.reload();
  await page.waitForSelector("#inspection .methods");
  assert.match(await content("#metrics"), /2.70초/);
  assert.match(await content("#metrics"), /4.15초/);
  assert.match(await content('[data-filter="miss"]'), /0/);
  assert.equal(await page.locator(".checks li").count(), 2);
});

test("custom QA requires opt-in to auto-action, excludes manual selectors, preserves drafts and avoids fabricated rates", async (t) => {
  const report = sampleReport();
  report.mode = "custom";
  report.cases = [{ ...report.cases[0], truth: null }];
  report.regression = { generated: 1, results: [], ms: 22 };
  const { page, posted } = await setup(t, report);
  assert.doesNotMatch(await page.innerText("#metrics"), /%/);
  await page.click("#regression summary");
  assert.match(await page.innerText("#regression"), /FRAMEPICK_QA_URL/);
  assert.match(await page.innerText("#regression"), /FRAMEPICK_QA_FILL/);
  assert.match(await page.innerText("#regression"), /FRAMEPICK_QA_SELECTOR/);
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth - innerWidth,
    ),
    0,
  );
  await page.click("#new-run");
  await page.fill("#url", "http://localhost:3000/");
  await page.fill("#goal", "검색창이 열립니다.");
  assert.equal(await page.locator("#auto").isChecked(), false);
  await page.click("#add-step");
  await page.fill("#steps .selector", "#open");
  await page.check("#auto");
  assert.match(await page.locator("#goal").getAttribute("placeholder"), /버튼/);
  assert.equal(await page.locator("#add-step").isDisabled(), true);
  await page.uncheck("#auto");
  assert.equal(await page.locator("#steps .selector").inputValue(), "#open");
  await page.fill("#steps .selector", "");
  await page.check("#auto");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup", { state: "hidden" });
  assert.deepEqual(posted.at(-1).steps, []);
  assert.equal(posted.at(-1).auto, true);
  await page.click("#new-run");
  assert.equal(await page.locator("#auto").isChecked(), false);
  await page.fill("#steps .selector", "#manual");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup", { state: "hidden" });
  assert.equal(posted.at(-1).auto, false);
  assert.equal(posted.at(-1).steps[0].selector, "#manual");
});

test("no regression download when the DOM verifier did not flag any finding", async (t) => {
  const report = sampleReport();
  report.regression = { generated: 0, ms: 0, results: [] };
  const { page } = await setup(t, report);
  assert.equal(await page.locator("#download-tests").isVisible(), false);
  assert.equal(
    await page.locator("#download-tests").getAttribute("href"),
    null,
  );
  assert.equal(await page.locator("#regression summary").isVisible(), false);
});

test("independent clock times stay separate from shared trace timings",async t=>{
  const r=sampleReport();
  r.wall={metrics:{"assisted.wall_ms":5300,"explored.wall_ms":3120,"explored.with_replay_ms":6120}};
  const {page}=await setup(t,r);
  assert.match(await page.locator("#criteria").textContent(),/5.30초.*3.12초.*6.12초/);
  await page.locator('[data-scope="full"]').click();
  assert.doesNotMatch(await page.locator("#criteria").textContent(),/6.12초/);
});
