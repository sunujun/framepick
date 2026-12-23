import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { chromium } from "playwright";

const origin = "http://127.0.0.1:49844";
const base = "/api/comparisons";
const web = path.resolve(import.meta.dirname, "../web");
const names = ["Qwen3-VL 4B", "Gemma 3 4B", "InternVL3 2B", "Qwen3-VL 8B"];

// Served only inside this browser context. No local server, images or DB needed.
function fixture(id) {
  const hosts = ["example.org", "news.example.com", "example.net", ""];
  const labels = ["랜딩", "목록", "목록", "도구"];
  const mlflow = "http://127.0.0.1:4807/#/experiments/1/runs/test";
  const models = names.map((name, i) => ({
    id: "model" + i,
    name,
    status: "complete",
    correct: 3,
    done: 4,
    failed: i === 3 ? 1 : 0,
    accuracy: 75,
    macro_f1: 70,
    mean_ms: 780,
    median_ms: 700,
    p90_ms: 1150,
    mean_all_ms: 781,
    peak_mib: 2048 + i * 1024,
    load_ms: 5000,
    mlflow,
    classes: [{ label: "목록", support: 2, correct: 1, f1: 50 }],
  }));
  return {
    id,
    title: "기준 실험 " + id,
    created: "2026-08-12T04:05:06Z",
    status: "complete",
    count: 4,
    protocol: "대표 유형 분류",
    mlflow,
    csv: base + "/" + id + "/results.csv",
    models,
    samples: hosts.map((host, i) => ({
      id: String(i + 1),
      host,
      label: labels[i],
      note: "검토 메모 <img src=X>",
      image: base + "/" + id + "/images/" + i + ".jpg",
      predictions: Object.fromEntries(
        models.map((m, j) => [
          m.id,
          {
            label: i === j ? (i === 3 ? null : "상세") : labels[i],
            error: i === j && i === 3 ? "시간 초과" : null,
            ms: 700,
            peak_mib: 2024,
          },
        ]),
      ),
    })),
  };
}

test("local comparison selection, drill-down, responsive display and an interrupted run", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({
    viewport: { width: 1380, height: 940 },
    locale: "ko-KR",
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("sample");
  const interrupted = {
    ...fixture("old"),
    status: "failed",
    error: "측정이 중단됐습니다.",
  };
  let runs = [report, interrupted],
    bad = false;
  await page.route("**/*", async (route) => {
    const { origin: source, pathname: uri } = new URL(route.request().url());
    assert.equal(origin, source);
    assert.equal(route.request().method(), "GET");
    if (uri === "/api/library")
      return route.fulfill({
        json: { items: [], boards: [], categories: [], colors: [] },
      });
    if (uri === base)
      return route.fulfill(bad ? { status: 500 } : { json: { runs } });
    if (uri.startsWith(base + "/") && uri.includes("/images/"))
      return route.fulfill({ path: path.join(web, "logo.svg") });
    if (uri.startsWith(base + "/"))
      return route.fulfill({
        json: runs.find((r) => uri === base + "/" + r.id),
      });
    return route.fulfill({
      path: path.join(web, uri === "/" ? "index.html" : uri),
    });
  });
  const shot = async (suffix) => {
    if (process.env.FRAMEPICK_TEST_SHOTS)
      await page.screenshot({
        path: path.join(
          process.env.FRAMEPICK_TEST_SHOTS,
          "comparison-" + suffix + ".png",
        ),
      });
  };
  const visible = () => page.locator("#samples button:visible").count();
  const fit = async () =>
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
      JSON.stringify(page.viewportSize()),
    );
  await page.goto(origin + "/");
  await page.click(".compare-link");
  await page.waitForSelector("#summary tr");
  assert.match(page.url(), /compare.html\?run=sample$/);
  assert.equal(await visible(), 4);
  assert.match(await page.innerText("#summary"), /2.00 GiB/);
  assert.equal(await page.getAttribute("#mlflow", "href"), report.mlflow);
  assert.equal(await page.getAttribute("#csv", "href"), origin + report.csv);
  await shot("wide");
  await page.click('[data-filter="wrong"]');
  await page.click("#focus-model-button");
  await page.getByRole("option", { name: names[1] }).click();
  assert.equal(await visible(), 1);
  assert.match(await page.innerText("#samples button:visible"), /news.example/);
  await page.click('[data-filter="different"]');
  assert.equal(await visible(), 3);
  await page.fill("input[type=search]", "news");
  assert.equal(await visible(), 1);
  await page.click("#samples button:visible");
  assert.equal(await page.innerText("#host"), "news.example.com");
  assert.match(await page.innerText("#truth"), /<img src=X>/);
  assert.equal(await page.locator("#truth img").count(), 0);
  await page.keyboard.press("Escape");
  await page.fill("input[type=search]", "missing");
  await page.click("#reset");
  await page.click("#classes");
  await page.click('[data-label="목록"]');
  assert.equal(await visible(), 2);
  await page.click("#samples button:visible");
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.innerText("#host"), "example.net");
  await page.keyboard.press("Escape");
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /25ms/);
  await page.keyboard.press("Escape");
  await page.click("#category-button");
  await page.keyboard.press("Home");
  await page.keyboard.press("Enter");
  await page.click('[data-filter="failed"]');
  assert.equal(await visible(), 1);
  await page.click("#samples button:visible");
  assert.match(await page.innerText("#predictions"), /시간 초과/);
  await page.click("#screen .close");
  await page.click('[data-filter="all"]');
  for (const width of [1060, 901, 850, 601, 600, 390, 320]) {
    await page.setViewportSize({ width, height: 880 });
    await fit();
    assert.ok(
      await page.evaluate(() =>
        Array.from(
          document.querySelectorAll(
            "#report,#summary tr,#summary td,#samples button",
          ),
        ).every((e) => e.scrollWidth <= e.clientWidth + 1),
      ),
      "table overflow " + width,
    );
  }
  await page.setViewportSize({ width: 390, height: 850 });
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot("narrow");
  await page.click("#samples button");
  await fit();
  await page.locator("#shot img").evaluate((i) => i.decode());
  assert.ok((await page.locator("#shot img").boundingBox()).height > 100);
  await shot("dialog");
  await page.click("#screen .close");
  await page.click("#run-button");
  await page.getByRole("option", { name: /기준 실험 old/ }).click();
  await page.waitForSelector("#warning");
  assert.match(page.url(), /run=old/);
  assert.match(await page.innerText("#warning"), /중단/);
  // A transient error must not send the user to a different experiment.
  await page.route(origin + base + "/old", (r) => r.fulfill({ status: 503 }), {
    times: 1,
  });
  await page.reload();
  await page.waitForSelector("#warning");
  assert.match(await page.innerText("#warning"), /읽지 못했습니다/);
  await page.click("#refresh");
  await page.waitForSelector("#summary tr");
  assert.match(page.url(), /run=old$/);
  assert.equal(
    await page.getAttribute("#csv", "href"),
    origin + interrupted.csv,
  );
  bad = true;
  await page.click("#run-button");
  await page.getByRole("option", { name: /기준 실험 sample/ }).click();
  await page.getByText(/읽지 못했습니다/).waitFor();
  assert.equal(await page.isVisible("#report"), false);
  assert.equal(await page.getAttribute("#csv", "href"), null);
  bad = false;
  await page.click("#refresh");
  await page.waitForURL("**/compare.html?run=sample");
  assert.equal(await page.getAttribute("#csv", "href"), origin + report.csv);
  runs = [];
  await page.click("#refresh");
  await page.waitForSelector("#notice");
  assert.match(await page.innerText("#notice"), /아직/);
  await page.click("#help");
  assert.match(await page.innerText("#info-body"), /framepick compare/);
  assert.match(
    await page.innerText("#info-body"),
    /변경사항 저장.*빠른 분석.*검토 완료/s,
  );
  await page.click("#info .close");
  bad = true;
  await page.click("#refresh");
  await page.waitForSelector("#warning");
  bad = false;
  runs = [report];
  await page.goto(origin + "/compare.html?run=unknown");
  await page.waitForSelector("#warning");
  assert.equal(await page.locator("#report").isVisible(), false);
  assert.deepEqual(errors, []);
});

test("repeat and stop send only selected IDs, report conflicts and follow the new run", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    viewport: { width: 360, height: 820 },
    reducedMotion: "reduce",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(4200);
  const errors = [],
    posts = [];
  const local = origin;
  const source = fixture("baseline");
  source.available_models = source.models.map((m, i) => ({
    id: m.id,
    name: m.name,
    ready: i !== 3,
  }));
  const runs = [source];
  let conflict = true;
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", async (route) => {
    const req = route.request(),
      { origin, pathname } = new URL(req.url());
    assert.equal(origin, local);
    if (req.method() === "POST") {
      assert.equal(req.headers()["x-framepick"], "local");
      assert.equal(req.headers()["content-type"], "application/json");
      posts.push([pathname, req.postDataJSON()]);
      if (pathname === base + "/baseline/repeat") {
        if (conflict)
          return route.fulfill({
            status: 409,
            json: { detail: "다른 비교가 실행 중입니다." },
          });
        const fresh = fixture("new");
        fresh.status = "running";
        fresh.mlflow = null;
        fresh.can_stop = true;
        fresh.models = fresh.models.slice(0, 2).map((m) => ({
          ...m,
          status: "pending",
          done: 0,
          correct: 0,
          median_ms: null,
          accuracy: null,
          macro_f1: null,
          peak_mib: null,
        }));
        fresh.samples.forEach((s) => (s.predictions = {}));
        source.active_id = fresh.id;
        runs.unshift(fresh);
        return route.fulfill({
          status: 202,
          json: { id: fresh.id, status: "running" },
        });
      }
      assert.equal(pathname, base + "/new/stop");
      Object.assign(runs[0], {
        status: "failed",
        error: "사용자가 실행을 중단했습니다.",
        can_stop: false,
      });
      return route.fulfill({ json: { status: "stopping" } });
    }
    if (pathname === base) return route.fulfill({ json: { runs } });
    if (pathname.includes("/images/"))
      return route.fulfill({ path: path.join(web, "logo.svg") });
    if (pathname.startsWith(base + "/"))
      return route.fulfill({
        json: runs.find((r) => pathname === base + "/" + r.id),
      });
    return route.fulfill({ path: path.join(web, pathname) });
  });
  await page.goto(local + "/compare.html");
  await page.click("#repeat");
  const boxes = page.locator("#models input"),
    confirm = page.locator("#operation [type=submit]");
  assert.ok(await boxes.nth(3).isDisabled());
  await boxes.nth(2).uncheck();
  await boxes.nth(1).uncheck();
  assert.ok(await confirm.isDisabled());
  await boxes.nth(1).check();
  assert.match(await page.innerText("#estimate"), /이전 평균/);
  if (process.env.FRAMEPICK_TEST_SHOTS)
    await page.screenshot({
      path: path.join(
        process.env.FRAMEPICK_TEST_SHOTS,
        "comparison-replay.png",
      ),
    });
  await confirm.click();
  await page.waitForSelector("#request-error:not(:empty)");
  assert.match(await page.innerText("#request-error"), /다른 비교/);
  const create = [base + "/baseline/repeat", { models: ["model0", "model1"] }];
  assert.deepEqual(posts, [create]);
  conflict = false;
  await confirm.click();
  await page.waitForSelector("#stop");
  assert.equal(new URL(page.url()).searchParams.get("run"), "new");
  assert.equal(await page.locator("#summary tr").count(), 2);
  assert.equal(await page.locator(".answer.pending").count(), 8);
  await page.click("#stop");
  await page.click("#cancel");
  assert.deepEqual(posts, [create, create]);
  await page.click("#run-button");
  await page.getByRole("option", { name: /기준 실험 baseline/ }).click();
  await page.waitForSelector("#active");
  assert.ok(await page.isHidden("#repeat"));
  await page.click("#active");
  await page.click("#stop");
  await confirm.click();
  await page.waitForSelector("#warning");
  assert.ok(await page.isHidden("#stop"));
  assert.deepEqual(posts, [create, create, [base + "/new/stop", {}]]);
  assert.deepEqual(errors, []);
});

test("first comparison uses only verified screens in the selected local board", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    viewport: { width: 366, height: 830 },
    locale: "ko-KR",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(3900);
  const runs = [],
    posts = [],
    errors = [];
  const catalog = {
    boards: [],
    available_models: names.map((name, i) => ({
      name,
      id: "m" + i,
      ready: i !== 1,
    })),
  };
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (route) => {
    const req = route.request(),
      uri = new URL(req.url());
    assert.equal(uri.origin, origin);
    if (req.method() === "POST") {
      assert.equal(uri.pathname, base + "/sources/boards/48");
      assert.equal(req.headers()["content-type"], "application/json");
      assert.equal(req.headers()["x-framepick"], "local");
      posts.push(req.postDataJSON());
      if (posts.length === 1)
        return route.fulfill({
          status: 409,
          json: { detail: "보드 확인이 필요합니다." },
        });
      const first = fixture("board48");
      first.samples.forEach((s) => (s.host = ""));
      runs.push(first);
      return route.fulfill({
        status: 202,
        json: { id: first.id, status: "running" },
      });
    }
    if (uri.pathname === base) return route.fulfill({ json: { runs } });
    if (uri.pathname === base + "/sources/boards")
      return route.fulfill({ json: catalog });
    if (uri.pathname.includes("/images/"))
      return route.fulfill({ path: path.join(web, "logo.svg") });
    if (uri.pathname === base + "/board48")
      return route.fulfill({ json: runs[0] });
    return route.fulfill({ path: path.join(web, uri.pathname) });
  });
  await page.goto(origin + "/compare.html");
  await page.click("#board");
  await page.waitForSelector("#library");
  const submit = page.locator("#operation [type=submit]");
  assert.ok(await submit.isDisabled());
  assert.equal(await page.getAttribute("#library", "href"), "/");
  await page.keyboard.press("Escape");
  catalog.active_id = "concurrent";
  await page.click("#board");
  await page.waitForSelector("#in-progress");
  assert.ok(await submit.isDisabled());
  assert.equal(
    await page.getAttribute("#in-progress", "href"),
    "?run=concurrent",
  );
  await page.click("#cancel");
  catalog.active_id = null;
  catalog.boards.push(
    {
      id: 10,
      total: 12,
      verified: 0,
      version: "1".repeat(64),
      title: "확인 전",
    },
    {
      id: 45,
      total: 1001,
      verified: 1001,
      version: "2".repeat(64),
      title: "큰 보드",
    },
    {
      id: 48,
      total: 6,
      verified: 4,
      version: "3".repeat(64),
      title: "검토를 마친 화면",
    },
  );
  await page.click("#board");
  await page.waitForSelector("#board-picker");
  assert.match(await page.innerText("#board-state"), /6장 중 확인한 4장/);
  assert.match(await page.innerText("#description"), /원본을 지워도/);
  assert.equal(await page.locator("#models :checked").count(), 2);
  await page.click("#source-board-button");
  await page.getByRole("option", { name: /큰 보드/ }).click();
  assert.ok(await submit.isDisabled());
  assert.match(await page.innerText("#board-state"), /1,000장/);
  await page.click("#source-board-button");
  await page.getByRole("option", { name: /확인 전/ }).click();
  assert.ok(await submit.isDisabled());
  await page.click("#source-board-button");
  await page.getByRole("option", { name: /검토를 마친/ }).click();
  assert.ok(await submit.isEnabled());
  if (process.env.FRAMEPICK_TEST_SHOTS)
    await page.screenshot({
      path: path.join(process.env.FRAMEPICK_TEST_SHOTS, "comparison-board.png"),
    });
  await submit.click();
  await page.waitForSelector("#request-error:not(:empty)");
  assert.ok(await submit.isDisabled());
  assert.deepEqual(posts[0], {
    models: ["m0", "m2"],
    verified: 4,
    version: "3".repeat(64),
  });
  catalog.boards[2].version = "4".repeat(64);
  await page.click("#reload-boards");
  await submit.click();
  await page.waitForSelector("#summary tr");
  assert.equal(new URL(page.url()).searchParams.get("run"), "board48");
  assert.equal(posts[1].version, "4".repeat(64));
  assert.match(await page.innerText("#samples button"), /화면 1/);
  assert.deepEqual(errors, []);
});

test("cascade exposes review outcomes, fallbacks, thresholds and memory without altering past experiments", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    viewport: { width: 1360, height: 1024 },
    locale: "ko-KR",
    reducedMotion: "reduce",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const old = fixture("old");
  const report = fixture("routing");
  const route = {
    ...report.models[0],
    id: "cascade",
    name: "Qwen 4B → 8B",
    reviewed: 3,
    review_failed: 1,
    changed: 2,
    fixed: 1,
    regressed: 1,
    threshold: 0.995,
    peak_mib: 11375,
    mean_ms: 2950,
    p90_ms: 6134,
  };
  report.models.push(route);
  for (const item of [report, old]) {
    item.available_models = report.models.map(({ id, name }) => ({
      id,
      name,
      ready: true,
    }));
  }
  report.samples.forEach((s, i) => {
    s.predictions.cascade = {
      label: i === 1 ? "랜딩" : s.label,
      first: i === 0 ? "상세" : s.label,
      confidence: [0.721, 0.99499998, null, 0.995][i],
      error: null,
      reviewed: i !== 3,
      ms: i === 3 ? 1900 : 6100,
      first_ms: 1900,
      review_ms: i === 3 ? null : 4200,
      peak_mib: 11375,
      review_error: i === 2 ? "응답 형식 오류 <img src=x>" : null,
    };
  });
  await page.route("**/*", (req) => {
    const uri = new URL(req.request().url());
    assert.equal(uri.origin, origin);
    assert.equal(req.request().method(), "GET");
    if (uri.pathname === base)
      return req.fulfill({ json: { runs: [report, old] } });
    if (uri.pathname.includes("/images/"))
      return req.fulfill({ path: path.join(web, "logo.svg") });
    if (uri.pathname.startsWith(base + "/"))
      return req.fulfill({
        json: uri.pathname.endsWith("/old") ? old : report,
      });
    return req.fulfill({ path: path.join(web, uri.pathname) });
  });
  await page.goto(origin + "/compare.html");
  await page.waitForSelector("#routing");
  assert.equal(await page.innerText("#review-count"), "3 / 4장");
  assert.match(await page.innerText("#review-rule"), /99.5% 미만/);
  assert.equal(await page.innerText("#changed-count"), "2건");
  assert.equal(await page.innerText("#fixed-count"), "1건");
  assert.equal(await page.innerText("#regressed-count"), "1건");
  assert.match(await page.innerText("#review-failures"), /실패 1건/);
  const filter = "[data-filter=reviewed]";
  assert.equal(await page.locator(".review-mark").count(), 3);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /동시 점유량/);
  assert.match(await page.innerText("#info-body"), /첫 토큰/);
  await page.keyboard.press("Escape");
  await page.click(filter);
  assert.equal(await page.locator("#samples button:visible").count(), 3);
  await page.click("#samples button");
  const detail = () => page.innerText(".routing-detail");
  assert.match(await detail(), /4B 첫 판정 · 상세 · 1.90초/);
  assert.match(await detail(), /72.1%/);
  assert.match(await detail(), /8B 재검토 · 랜딩 · 4.20초/);
  await page.keyboard.press("ArrowRight");
  assert.match(await detail(), /99.5% 미만/);
  await page.keyboard.press("ArrowRight");
  assert.match(await detail(), /확인 불가/);
  assert.match(await detail(), /4B 판정 유지/);
  assert.equal(await page.locator(".routing-detail img").count(), 0);
  await page.keyboard.press("Escape");
  await page.fill("[type=search]", "news");
  assert.equal(await page.innerText(filter + " span"), "1");
  await page.fill("[type=search]", "");
  await page.click("[data-filter=all]");
  await page.locator("#samples button").last().click();
  assert.match(await detail(), /재검토 생략/);
  await page.keyboard.press("Escape");
  for (const width of [1360, 1060, 901, 601, 600, 390, 320]) {
    await page.setViewportSize({ width, height: 1050 });
    assert.ok(
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          Array.from(
            document.querySelectorAll(
              "#report,#routing,#summary tr,#summary td,#samples button",
            ),
          ).every((e) => e.scrollWidth <= e.clientWidth + 1),
      ),
      "overflow " + width,
    );
    if (process.env.FRAMEPICK_TEST_SHOTS && [1360, 320, 390].includes(width)) {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: path.join(
          process.env.FRAMEPICK_TEST_SHOTS,
          "cascade-" + width + ".png",
        ),
      });
    }
  }
  await page.click("#repeat");
  assert.equal(await page.isVisible("#cascade-hint"), true);
  await page.locator("[value=cascade][type=checkbox]").uncheck();
  assert.equal(await page.isVisible("#cascade-hint"), false);
  await page.click("#cancel");
  await page.click(filter);
  await page.click("#run-button");
  await page.getByRole("option", { name: /기준 실험 old/ }).click();
  await page.waitForURL("**/compare.html?run=old");
  assert.ok(await page.isHidden("#routing"));
  assert.ok(await page.isHidden(filter));
  assert.equal(await page.locator("#samples button:visible").count(), 4);
  await page.click("#repeat");
  assert.equal(
    await page.locator("[value=cascade][type=checkbox]").isChecked(),
    false,
  );
  assert.deepEqual(errors, []);
});

test("disagreement review has separate precision and recall, pooled review filter and per-screen evidence", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    viewport: { width: 1380, height: 1080 },
    locale: "ko-KR",
    reducedMotion: "reduce",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(3600);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const run = fixture("dual");
  const first = {
    ...run.models[0],
    id: "cascade",
    name: "Qwen 4B → 8B",
    reviewed: 2,
    changed: 1,
    fixed: 1,
    regressed: 0,
    threshold: 0.999,
    first_errors: 2,
    routed_errors: 1,
    error_precision: 50,
    error_recall: 50,
  };
  const second = {
    ...first,
    id: "consensus",
    name: "Qwen 4B → 8B (불일치 반영)",
    changed: 2,
    fixed: 2,
    correct: 4,
    accuracy: 100,
    routed_errors: 2,
    error_precision: 100,
    error_recall: 100,
  };
  run.models.push(first, second);
  run.available_models = run.models.map(({ id, name }) => ({
    id,
    name,
    ready: true,
  }));
  run.samples.forEach((s, i) => {
    const reviewed = i < 2;
    const p = (s.predictions.cascade = {
      first: i === 0 || i === 2 ? "상세" : s.label,
      label: i === 2 ? "상세" : s.label,
      confidence: [0.994, 0.981, 0.9995, 1][i],
      reviewed,
      error: null,
      first_ms: 1900,
      review_ms: reviewed ? 4000 : null,
      ms: reviewed ? 5900 : 1900,
      peak_mib: 11000,
    });
    const revisited = i === 0 || i === 2;
    s.predictions.consensus = {
      ...p,
      label: s.label,
      reviewed: revisited,
      review_ms: revisited ? 4000 : null,
      ms: (revisited ? 5900 : 1900) + (i === 3 ? 0 : 122),
      classifier: i === 3 ? null : s.label,
      siglip: i === 3 ? null : s.label,
      signal_ms: i === 3 ? null : 122,
      effective_threshold: [0.9999, 0.95, 0.9999, 0.999][i],
    };
  });
  const item = {
    id: 1,
    revision: 2,
    title: "로컬 화면",
    tags: [],
    boards: [],
    width: 800,
    height: 600,
    category: "목록",
    platform: "웹",
    theme: "라이트",
    colors: [],
    similar: [],
    report: { suggestions: [] },
  };
  await page.route("**/*", (req) => {
    const uri = new URL(req.request().url());
    assert.equal(uri.origin, origin);
    const url = uri.pathname;
    if (url === base) return req.fulfill({ json: { runs: [run] } });
    if (url.includes("/images/") || url.startsWith("/media/"))
      return req.fulfill({ path: path.join(web, "logo.svg") });
    if (url === base + "/dual") return req.fulfill({ json: run });
    if (url === "/api/library")
      return req.fulfill({
        json: {
          items: [item],
          categories: ["목록"],
          boards: [],
          colors: [],
          cascadeReady: true,
        },
      });
    if (url === "/api/screens/1") return req.fulfill({ json: item });
    if (url === "/api/screens/1/classify")
      return req.fulfill({
        json: {
          ...run.samples[2].predictions.consensus,
          predicted: "목록",
          wall_ms: 8200,
        },
      });
    return req.fulfill({
      path: path.join(web, url === "/" ? "index.html" : url),
    });
  });
  await page.goto(origin + "/compare.html");
  await page.waitForSelector("#routing");
  assert.equal(await page.locator(".route-summary").count(), 2);
  assert.match(
    await page.innerText("[data-route=cascade]"),
    /정밀도 50% \(1\/2\)/,
  );
  assert.match(
    await page.innerText("[data-route=consensus]"),
    /재현율 100% \(2\/2\)/,
  );
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /Vision 하위 프로세스/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=reviewed]");
  assert.equal(await page.locator("#samples button:visible").count(), 3);
  await page.locator("#samples button:visible").last().click();
  const details = page.locator(".routing-detail");
  assert.match(await details.first().innerText(), /재검토 생략/);
  assert.match(
    await details.last().innerText(),
    /화면 분류기 목록 · SigLIP 목록/,
  );
  assert.match(await details.last().innerText(), /기준 99.99%/);
  assert.match(await details.last().innerText(), /보조 분석 122ms/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=all]");
  await page.locator("#samples button").last().click();
  assert.match(await details.last().innerText(), /보조 분석 생략/);
  await page.keyboard.press("Escape");
  for (const width of [1380, 1010, 901, 601, 360, 320]) {
    await page.setViewportSize({ width, height: 1100 });
    await page.evaluate(() => window.scrollTo(0, 0));
    assert.ok(
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          Array.from(
            document.querySelectorAll(
              "#report,.route-summary,#summary tr,#summary td,#samples button",
            ),
          ).every((e) => e.scrollWidth <= e.clientWidth + 1),
      ),
      "overflow " + width,
    );
    if (process.env.FRAMEPICK_TEST_SHOTS && [1380, 901, 320].includes(width))
      await page.screenshot({
        path: path.join(
          process.env.FRAMEPICK_TEST_SHOTS,
          "consensus-" + width + ".png",
        ),
      });
  }
  await page.click("#repeat");
  assert.equal(await page.isVisible("#consensus-hint"), true);
  await page.locator("[value=consensus][type=checkbox]").uncheck();
  assert.equal(await page.isVisible("#consensus-hint"), false);
  await page.click("#cancel");
  await page.goto(origin + "/");
  await page.click("button.preview");
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /적용 기준 99.99%/);
  assert.match(
    await page.innerText("#routing-result"),
    /화면 분류기 목록 · SigLIP 목록/,
  );
  assert.deepEqual(errors, []);
});

test("queued progress survives deferred rows and a sleep warning keeps polling for MLflow", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    locale: "ko-KR",
    reducedMotion: "reduce",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(4000);
  await page.clock.install();
  const run = fixture("progress");
  const queued = {
    ...run.models[1],
    id: "queued",
    name: "Qwen 4B → 8B (모아서 재검토)",
    threshold: 0.999,
    reviewed: 3,
    first_done: 4,
    waiting: 0,
    mean_ms: 550,
    median_ms: 540,
    p90_ms: 620,
  };
  const link = run.mlflow;
  run.models = [run.models[0], queued];
  run.params = { timing_valid: false };
  run.error = "잠자기 또는 시스템 시간 변경이 감지됐습니다.";
  run.mlflow = null;
  const partial = structuredClone(run);
  partial.status = "running";
  Object.assign(partial.models[1], {
    status: "running",
    first_done: 3,
    waiting: 3,
    reviewed: 0,
    done: 0,
    correct: 0,
  });
  for (const s of run.samples) s.predictions.queued = s.predictions.model1;
  let report = partial;
  await page.route("**/*", (r) => {
    const url = new URL(r.request().url());
    assert.equal(url.origin, origin);
    assert.equal(r.request().method(), "GET");
    if (url.pathname === base) return r.fulfill({ json: { runs: [report] } });
    if (url.pathname === base + "/progress") return r.fulfill({ json: report });
    if (url.pathname.includes("/images/"))
      return r.fulfill({ path: path.join(web, "logo.svg") });
    return r.fulfill({ path: path.join(web, url.pathname) });
  });
  await page.goto(origin + "/compare.html");
  await page.waitForSelector(".queue-progress");
  assert.match(await page.innerText(".queue-progress"), /4B 1차 판정 3\/4/);
  assert.match(await page.innerText(".queue-progress"), /8B 재검토 대기 3장/);
  assert.match(await page.innerText("#warning"), /잠자기/);
  report = run;
  await page.clock.fastForward(5000);
  await page.waitForSelector('#state[data-status="complete"]');
  assert.equal(await page.locator(".queue-progress").count(), 0);
  assert.equal(await page.locator("#summary td.best").count(), 1);
  assert.equal(
    await page.getAttribute("#summary td.best", "data-title"),
    "최대 메모리",
  );
  assert.ok(await page.isHidden("#mlflow"));
  run.mlflow = link;
  await page.clock.fastForward(5000);
  await page.waitForSelector("#mlflow");
  assert.equal(await page.getAttribute("#mlflow", "href"), link);
  assert.ok(await page.isVisible("#warning"));
});

test("resident, immediate and queued review show distinct switch costs and exclude queue wait", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({
    locale: "ko-KR",
    reducedMotion: "reduce",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(3200);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const run = fixture("scheduling");
  const token = {
    ...run.models[0],
    id: "cascade",
    name: "Qwen 4B → 8B",
    threshold: 0.999,
    reviewed: 1,
    review_failed: 0,
    changed: 1,
    fixed: 1,
    regressed: 0,
    first_errors: 2,
    routed_errors: 1,
    error_precision: 100,
    error_recall: 50,
  };
  const lazy = {
    ...token,
    id: "lazy",
    name: "Qwen 4B → 8B (필요할 때 로드)",
    switch_total_ms: 3750,
    reload4_count: 1,
    load8_count: 1,
  };
  const queued = {
    ...lazy,
    id: "queued",
    name: "Qwen 4B → 8B (모아서 재검토)",
    switch_total_ms: 2760,
    reload4_count: 0,
    load8_count: 1,
    wait_mean_ms: 7310,
  };
  const strategies = [token, lazy, queued];
  const all = [
    ...run.models,
    ...strategies,
    { ...token, id: "consensus", name: "Qwen 4B → 8B (불일치 반영)" },
  ];
  run.models = strategies;
  run.available_models = all.map(({ id, name }) => ({ id, name, ready: true }));
  run.samples.forEach((s, i) => {
    // Different routed sets force the review filter to take the union, even
    // when queued rows finish in a different order from the input IDs.
    for (const [idx, m] of strategies.entries()) {
      const reviewed = i === idx;
      const load4 = m.id === "lazy" && i === 2 ? 1000 : 0;
      const load8 = reviewed && m.id !== "cascade" ? 2500 : 0;
      const unload = load8 ? (m.id === "lazy" ? 250 : 260) : 0;
      const cost = load4 + load8 + unload;
      s.predictions[m.id] = {
        label: i === 3 ? "상세" : s.label,
        first: reviewed || i === 3 ? "상세" : s.label,
        confidence: reviewed ? 0.98 : 1,
        reviewed,
        error: null,
        first_ms: 1900,
        review_ms: reviewed ? 4000 : null,
        ms: 1900 + (reviewed ? 4000 : 0) + cost,
        peak_mib: m.id === "cascade" ? 11000 : 7200,
        ...(m.id === "cascade"
          ? {}
          : {
              switch_ms: cost,
              load4_ms: load4,
              load8_ms: load8,
              unload_ms: unload,
            }),
        ...(m.id === "queued" && reviewed ? { wait_ms: 7310 } : {}),
      };
    }
  });
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    assert.equal(u.origin, origin);
    assert.equal(r.request().method(), "GET");
    if (u.pathname === base) return r.fulfill({ json: { runs: [run] } });
    if (u.pathname.includes("/images/"))
      return r.fulfill({ path: path.join(web, "logo.svg") });
    if (u.pathname === base + "/scheduling") return r.fulfill({ json: run });
    return r.fulfill({ path: path.join(web, u.pathname) });
  });
  await page.goto(origin + "/compare.html");
  await page.waitForSelector("#routing");
  assert.equal(await page.locator(".route-summary").count(), 3);
  assert.match(
    await page.innerText("[data-route=lazy]"),
    /모델 교체 합계 3.75초/,
  );
  assert.match(await page.innerText("[data-route=lazy]"), /4B 재시작 1회/);
  assert.match(
    await page.innerText("[data-route=queued]"),
    /재검토 평균 대기\s*7.31초/,
  );
  assert.match(await page.innerText("[data-route=queued]"), /8B 시작 1회/);
  assert.equal(
    await page.locator("[data-route=cascade] .switch-cost").count(),
    0,
  );
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /평균·중앙값·P90에서 제외/);
  assert.match(await page.innerText("#info-body"), /한 번에 한 모델/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=reviewed]");
  assert.equal(await page.locator("#samples button:visible").count(), 3);
  await page.locator("#samples button:visible").last().click();
  const details = page.locator(".routing-detail");
  assert.match(await details.nth(1).innerText(), /4B 재시작 1.00초/);
  assert.match(await details.last().innerText(), /8B 시작 2.50초/);
  assert.match(await details.last().innerText(), /종료 합계 260ms/);
  assert.match(await details.last().innerText(), /별도 대기 7.31초/);
  assert.match(await page.innerText("#predictions"), /8.66초/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#lazy-hint"));
  assert.ok(await page.isVisible("#queued-hint"));
  await page.locator("input[value=queued]").uncheck();
  assert.ok(await page.isHidden("#queued-hint"));
  await page.click("#cancel");
  for (const models of [strategies, all]) {
    run.models = models;
    await page.reload();
    await page.waitForSelector("#routing");
    for (const width of [1380, 1050, 970, 901, 601, 390, 320]) {
      await page.setViewportSize({ width, height: 960 });
      assert.ok(
        await page.evaluate(
          () =>
            document.documentElement.scrollWidth <= innerWidth &&
            Array.from(
              document.querySelectorAll(
                "#report,.route-summary,#summary tr,#summary td,#samples button",
              ),
            ).every((e) => e.scrollWidth <= e.clientWidth + 1),
        ),
        "overflow " + width + " with " + models.length + " models",
      );
    }
  }
  assert.deepEqual(errors, []);
});
