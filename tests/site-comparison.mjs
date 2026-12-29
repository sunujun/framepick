import { test } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { chromium } from "playwright";

const origin = "http://127.0.0.1:49844";
const base = "/api/comparisons";
const web = path.resolve(import.meta.dirname, "../web");
const names = ["Qwen3-VL 4B", "Gemma 3 4B", "InternVL3 2B", "Qwen3-VL 8B"];
const compactName = "Qwen 4B → 8B (4B 입력 축소)";
const modalEvidence = {
  first: "설정", reviewer: "로그인", predicted: "설정", disputed: true,
  cue4: "활성 창 · 환경 설정·동의 선택지 / 배경 · 동등한 항목 여러 개를 탐색",
  cue8: "활성 창 · 알림·확인 요청 / 배경 · 서비스·기관 소개와 진입 버튼",
  decision: "배경보다 활성 창에서 요구하는 작업을 우선했습니다.",
  modal_box: [0.25, 0.1, 0.5, 0.4], modal_active: true, modal_trigger: true,
  foreground: "설정", background: "랜딩", confidence: 0.9999998,
  effective_threshold: 0.999, high_review: true, reviewed: true,
  first_ms: 1100, evidence4_ms: 320, review_ms: 4000, wait_ms: 3220,
};
const fusedModal = {
  first: "도구", reviewer: "설정", predicted: "설정", disputed: true,
  layer4: "page", layer8: "modal", is_banner: false, visual_layer: "panel",
  cue4: "변환 입력", cue8: "동의 선택지", decision: "모달에서 요구한 동작을 우선했습니다.",
  modal_box: [0.25, 0.1, 0.25, 0.2], modal_active: true, modal_trigger: true,
  foreground: "설정", background: "도구", confidence: 0.9999987,
  effective_threshold: 0.998, high_review: true, reviewed: true,
  review_reason: "모달 후보와 본문 판정이 달랐습니다.", review_view: "focus", review_edge: 640,
  first_ms: 1200, review_ms: 2000, wait_ms: 2200,
};
const searchModal = {
  ...fusedModal, predicted: "기타", foreground: "기타", review_edge: 768,
  cue8: "검색 입력란과 추천 목록", decision: "열린 검색창의 작업을 우선했습니다.",
  search_signal: "suggestions", search_state: "active", banner_signal: "none",
  scan_ms: 163, scan_overlap_ms: 111, wait_guard: false,
};
const resultPanel = {
  ...searchModal, surface_kind: "side", task_signal: "items", search_task: "results",
  foreground: "목록", predicted: "목록", decision: "여러 결과 항목을 탐색하는 작업을 우선했습니다.",
  search_signal: "drawer", modal_box: [0.6, 0, 0.4, 1],
};
const visualSearch = {
  ...searchModal, search_signal: "drawer", banner_signal: "unavailable",
  surface_kind: "expanded", task_signal: "unclear", search_task: "query",
  pixel_icon: true, pixel_field: true, pixel_cue: "shade", pixel_ms: 2.5,
};
const detectedSearch = {
  ...visualSearch, pixel_icon: false, pixel_field: false, pixel_cue: "none",
  region_kind: "search", region_box: [0.25, 0.1, 0.5, 0.4],
  region_ms: 4.75, region_used: true, region_score: 0.914,
};
const spatialResult = {
  ...detectedSearch, predicted: "목록", foreground: "목록", task_signal: "items",
  search_task: "results", search_signal: "suggestions", banner_signal: "none",
  region_used: false, region_score: 0.42, field_score: 0.95, relation_score: 0.81,
  field_box: [0.25, 0.1, 0.25, 0.05], result_box: [0.25, 0.15, 0.25, 0.15],
  decision: "검색 결과 목록에서 항목을 고르는 화면입니다.", focus_reason: "detail",
};

const refinedResult = {
  ...spatialResult, box_adjusted: true, pre_box: [0.2, 0.05, 0.6, 0.5], pre_conflict: "목록", conflict_score: 0.723,
  conflict_choice: "review", predicted: "설정", decision: "8B가 고른 유형을 채택했습니다.",
};

const semanticResult = {
  ...refinedResult, pre_retry: "설정", predicted: "목록", retry_status: "changed",
  retry_reason: "role_conflict", retry_label: "목록", retry_ms: 2200,
  element_role: "results", element_ms: 4, element_score: 0.96, gap_score: 0.018, retry_action: "browse",
};

const utilityResult = {
  ...semanticResult, route_kind: "promote", retry_evidence: "results", retry_reason: "error_risk",
  error_risk: 0.717, expected_gain: 0.133, expected_seconds: 5.22,
};

const focusResult = {
  ...utilityResult, predicted: "설정", reviewer: "설정", pre_guard: "기타", guard_action: "interior",
  first: "기타", element_role: "settings", foreground: "설정", search_state: "unknown", search_task: "unknown",
  cue8: "동의 선택지", decision: "창 내부의 설정 항목을 우선했습니다.",
  pre_retry: "설정", retry_status: "skip", retry_ms: 0, retry_reason: "none", retry_evidence: null,
  retry_label: null, retry_action: null, review_view: "interior", interior_box: [0.15, 0.2, 0.7, 0.5],
  marginal_gain: 0, marginal_seconds: 0, question_seconds: 0, retry_probability: 0, question_candidate: "none",
  route_kind: "protect",
};

const originResult = {
  ...focusResult, search_state: "active", search_task: "query", foreground: "기타",
  review_view: "focus", interior_box: null, guard_action: "unchanged", element_role: "results",
  first: "기타", reviewer: "기타", predicted: "기타", pre_retry: "기타",
  owner_score: 0.83, owner_action: "results", before_owner: "기타",
  protect_score: 0.72, protect_veto: true, before_protect: "목록",
  probe_bucket: "missing_results", cue8: "검색어 입력", decision: "첫 답을 유지했습니다.",
};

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
  assert.match(await page.innerText("#info-body"), /--models mapped compact/);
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
  // Even if the server lists this experiment first, the board defaults stay unchanged.
  catalog.available_models.unshift({
    id: "compact",
    name: compactName,
    ready: true,
  });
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
  const compactBox = page.locator("input[value=compact]");
  assert.equal(await compactBox.isChecked(), false);
  assert.ok(await page.isHidden("#compact-hint"));
  await compactBox.check();
  assert.ok(await page.isVisible("#compact-hint"));
  assert.match(await page.innerText("#compact-hint"), /작은 글씨/);
  await compactBox.uncheck();
  assert.ok(await page.isHidden("#compact-hint"));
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
          consensusReady: true,
        },
      });
    if (url === "/api/screens/1") return req.fulfill({ json: item });
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().evidence) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, evidence: true });
      return req.fulfill({ json: { ...modalEvidence, wall_ms: 7820 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().fused) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, fused: true });
      return req.fulfill({ json: { ...fusedModal, wall_ms: 6830 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().banner) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, banner: true });
      return req.fulfill({
        json: {
          ...fusedModal, wall_ms: 6950, banner_signal: "consent",
          scan_ms: 172, scan_overlap_ms: 130, wait_guard: false,
        },
      });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().search) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, search: true });
      return req.fulfill({ json: { ...searchModal, wall_ms: 6970 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().surface) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, surface: true });
      return req.fulfill({ json: { ...resultPanel, wall_ms: 6800 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().pixel) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, pixel: true });
      return req.fulfill({ json: { ...visualSearch, wall_ms: 6700 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().detector) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, detector: true });
      return req.fulfill({ json: { ...detectedSearch, wall_ms: 6850 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().spatial) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, spatial: true });
      return req.fulfill({ json: { ...spatialResult, wall_ms: 6810 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().origin) {
      const data = req.request().postDataJSON();
      assert.deepEqual(data, { revision: 2, origin: true, ...(data.refresh ? { refresh: true } : {}) });
      return req.fulfill({ json: { ...originResult, cache_hit: !data.refresh, cache_ms: 0.06, wall_ms: data.refresh ? 5300 : 5 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().focus) {
      const data = req.request().postDataJSON();
      assert.deepEqual(data, { revision: 2, focus: true, ...(data.refresh ? { refresh: true } : {}) });
      return req.fulfill({ json: { ...focusResult, cache_hit: !data.refresh, cache_ms: 0.05, wall_ms: data.refresh ? 5100 : 5 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().utility) {
      const data = req.request().postDataJSON();
      assert.deepEqual(data, { revision: 2, utility: true, ...(data.refresh ? { refresh: true } : {}) });
      return req.fulfill({ json: {
        ...utilityResult, cache_hit: !data.refresh, cache_ms: 0.05, wall_ms: data.refresh ? 7500 : 5,
      } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().semantic) {
      const data = req.request().postDataJSON();
      assert.deepEqual(data, { revision: 2, semantic: true, ...(data.refresh ? { refresh: true } : {}) });
      return req.fulfill({ json: {
        ...semanticResult, cache_hit: !data.refresh, cache_ms: 0.05, wall_ms: data.refresh ? 7400 : 5,
      } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().refined) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, refined: true });
      return req.fulfill({ json: { ...refinedResult, wall_ms: 6840 } });
    }
    if (url === "/api/screens/1/classify" && req.request().postDataJSON().calibrated) {
      assert.deepEqual(req.request().postDataJSON(), { revision: 2, calibrated: true });
      return req.fulfill({
        json: {
          first: "랜딩", confidence: 0.9999876, effective_threshold: 0.999995,
          reviewed: true, high_review: true, predicted: "목록", wall_ms: 8300,
        },
      });
    }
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
  await page.check("#use-consensus");
  await page.check("#use-calibrated");
  assert.equal(await page.isChecked("#use-consensus"), false);
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  const detail = await page.innerText("#routing-result");
  assert.match(detail, /추가 검토/);
  assert.match(detail, /99.99876% · 적용 기준 99.9995%/);
  assert.match(detail, /4B 랜딩 → 8B 목록/);
  assert.match(detail, /두 모델의 판단이 다릅니다/);
  assert.equal(await page.isChecked("#use-evidence"), false);
  await page.check("#use-evidence");
  assert.equal(await page.isChecked("#use-calibrated"), false);
  assert.equal(await page.isVisible("#routing-result summary"), false);
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  const evidenceDetail = await page.innerText("#routing-result");
  assert.match(evidenceDetail, /4B·8B 불일치/);
  assert.match(evidenceDetail, /모달로 보이는 창/);
  assert.doesNotMatch(evidenceDetail, /오답이 잦았던 점수라|→ 8B 설정/);
  assert.deepEqual(await page.locator("#routing-result dd strong").allTextContents(),
    ["설정", "로그인", "설정", "랜딩", "설정"]);
  assert.ok(evidenceDetail.includes(modalEvidence.cue4) && evidenceDetail.includes(modalEvidence.cue8));
  assert.equal(await page.isChecked("#use-fused"), false);
  await page.check("#use-fused");
  assert.equal(await page.isChecked("#use-evidence"), false);
  assert.equal(await page.isVisible("#routing-result summary"), false);
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  const fusion = await page.innerText("#routing-result");
  assert.match(fusion, /99.99987% · 적용 기준 99.8%/);
  assert.match(fusion, /긴 변 640px/);
  assert.ok(fusion.includes(fusedModal.review_reason));
  assert.doesNotMatch(fusion, /별도 관찰|오답이 잦았던|250장|보조 분석|창에서 4B가/);
  assert.equal(await page.isChecked("#use-banner"), false);
  await page.check("#use-banner");
  assert.equal(await page.isChecked("#use-fused"), false);
  assert.ok(await page.isHidden("#routing-result summary"));
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  const banner = await page.innerText("#routing-result");
  assert.match(banner, /기기 내 OCR · 동의 요청/);
  assert.match(banner, /전체 172ms · 그중 4B와 동시 처리 130ms/);
  assert.doesNotMatch(banner, /별도 관찰|250장|보조 분석|앞당겼습니다/);
  assert.equal(await page.isChecked("#use-search"), false);
  await page.check("#use-search");
  assert.equal(await page.isChecked("#use-banner"), false);
  assert.match(await page.innerText("#routing-result"), /실제 입력 포커스는 확인할 수 없습니다/);
  await page.click("[data-do=classify]");
  await page.click("#routing-result summary");
  const searchResult = await page.innerText("#routing-result");
  assert.match(searchResult, /열린 검색창 · 추천·최근 검색/);
  assert.match(searchResult, /전체 163ms · 그중 4B와 동시 처리 111ms/);
  assert.match(searchResult, /열린 검색창의 작업을 우선했습니다/);
  assert.equal(await page.isChecked("#use-surface"), false);
  await page.check("#use-surface");
  assert.equal(await page.isChecked("#use-search"), false);
  assert.match(await page.innerText("#routing-result"), /실제 입력 포커스는 확인할 수 없습니다/);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const surfaceResult = await page.innerText("#routing-result");
  assert.match(surfaceResult, /검색창 형태 · 측면 패널/);
  assert.match(surfaceResult, /검색 작업 · 결과 탐색/);
  assert.deepEqual(await page.locator("#routing-result dd strong").allTextContents(),
    ["도구", "설정", "목록", "도구", "목록"]);
  assert.equal(await page.isChecked("#use-pixel"), false);
  await page.check("#use-pixel");
  assert.equal(await page.isChecked("#use-surface"), false);
  assert.match(await page.innerText("#routing-result"), /글자를 읽을 수 없어도/);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const pixel = await page.innerText("#routing-result");
  assert.match(pixel, /이미지 단서 · 돋보기 · 입력란 윤곽/);
  assert.match(pixel, /글자 없이 열린 창 확인 · 배경 가림 또는 영역 경계/);
  assert.match(pixel, /기기 내 OCR · 판독 불가/);
  assert.match(pixel, /이미지 탐지 2.5ms · 전체 분석 시간에 포함/);
  assert.match(pixel, /검색 작업 · 검색어 입력/);
  assert.equal(await page.isChecked("#use-detector"), false);
  await page.check("#use-detector");
  assert.equal(await page.isChecked("#use-pixel"), false);
  assert.match(await page.innerText("#routing-result"), /점선은 쓰지 않은 후보/);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const detection = await page.innerText("#routing-result");
  assert.match(detection, /검색창 후보 · 채택 · 탐지 점수 0.914/);
  assert.match(detection, /영역 탐지 4.75ms/);
  assert.match(detection, /8B 입력 · 축소한 원본과 확대한 검색창 영역을 합친 이미지 · 긴 변 768px/);
  assert.match(detection, /열린 검색창/);
  assert.match(detection, /기기 내 OCR · 판독 불가/);
  assert.doesNotMatch(detection, /이미지만으로 열린 창 미확인/);
  const box = page.locator("#art #learned-region.used");
  assert.ok(await box.isVisible());
  assert.deepEqual(await box.evaluate(({ style: s }) => [s.left, s.top, s.width, s.height]),
    ["25%", "10%", "50%", "40%"]);
  await page.getByRole("button", {name: "탐지 영역 숨기기"}).click();
  assert.ok(await box.isHidden());
  await page.getByRole("button", {name: "탐지 영역 표시"}).click();
  assert.ok(await box.isVisible());
  assert.equal(await page.isChecked("#use-spatial"), false);
  await page.check("#use-spatial");
  assert.equal(await page.isChecked("#use-detector"), false);
  assert.equal(await box.count(), 0);
  assert.match(await page.innerText("#routing-result"), /입력란과 결과 목록의 위치/);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const spatial = await page.innerText("#routing-result");
  assert.match(spatial, /선택 확대 · 확대 재검토/);
  assert.match(spatial, /입력란 점수 0.95 · 관계 점수 0.81/);
  for (const id of ["region", "field", "result"])
    assert.ok(await page.isVisible("#learned-" + id));
  await page.getByRole("button", {name: "입력란 숨기기"}).click();
  assert.ok(await page.isHidden("#learned-field"));
  assert.ok(await page.isVisible("#learned-result"));
  await page.getByRole("button", {name: "확대 범위 표시"}).click();
  assert.ok(await page.isVisible("#learned-focus"));
  assert.equal(await page.locator("#learned-focus").evaluate(b => b.style.width), "25%");
  assert.equal(await page.isChecked("#use-refined"), false);
  await page.check("#use-refined");
  assert.equal(await page.isChecked("#use-spatial"), false);
  assert.equal(await page.locator("#art .learned-box").count(), 0);
  assert.match(await page.innerText("#routing-result"), /영역 경계/);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const refined = await page.innerText("#routing-result");
  assert.match(refined, /영역 경계 보정/);
  assert.match(refined, /8B 선택 · 후보 점수 0.723/);
  assert.match(refined, /선택 확대 · 확대 재검토/);
  assert.deepEqual(await page.locator("#routing-result dd strong").allTextContents(),
    ["도구", "설정", "목록", "도구", "목록", "설정"]);
  for (const id of ["region", "field", "result"])
    assert.ok(await page.isVisible("#learned-" + id));
  assert.ok(await page.isHidden("#learned-pre"));
  await page.getByRole("button", {name: "보정 전 표시"}).click();
  assert.ok(await page.isVisible("#learned-pre"));
  assert.equal(await page.locator("#learned-pre").evaluate(b => b.style.width), "60%");
  assert.ok(await page.isHidden("#cache-option"));
  await page.check("#use-semantic");
  assert.ok(await page.isVisible("#cache-option"));
  assert.equal(await page.isChecked("#use-refined"), false);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  const semantic = await page.innerText("#routing-result");
  assert.match(semantic, /저장한 결과 사용/);
  assert.match(semantic, /요소 역할 · 검색 결과/);
  assert.match(semantic, /8B 추가 확인 · 유형 변경/);
  assert.doesNotMatch(semantic, /2200|2,200|2\.2초/);
  assert.ok(await page.isVisible("#learned-region"));
  await page.check("#refresh-semantic");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.doesNotMatch(await page.innerText("#routing-result"), /저장한 결과 사용/);
  assert.match(await page.innerText("#routing-result"), /준비 포함 7\.4초/);
  await page.check("#use-utility");
  assert.ok(await page.isVisible("#cache-option"));
  assert.equal(await page.isChecked("#refresh-semantic"), false);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /저장한 결과 사용/);
  assert.match(await page.innerText("#routing-result"), /추가 확인 단서 · 검색 결과 항목/);
  await page.check("#refresh-semantic");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /준비 포함 7\.5초/);
  await page.check("#use-focus");
  assert.ok(await page.isVisible("#cache-option"));
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /배경을 제외한 창 내부만/);
  await page.click('[aria-controls="learned-focus"]');
  assert.equal(await page.locator("#learned-focus").evaluate((el) => el.style.width), "70%");
  assert.match(await page.innerText("#routing-result"), /저장한 결과 사용/);
  await page.check("#refresh-semantic");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /준비 포함 5\.1초/);
  await page.check("#use-origin");
  assert.ok(await page.isVisible("#cache-option"));
  assert.equal(await page.isChecked("#use-focus"), false);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /검색창 소속 확률 · 83.0%/);
  assert.match(await page.innerText("#routing-result"), /첫 답 보호 · 4B 판정 유지/);
  await page.check("#refresh-semantic");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result summary");
  assert.match(await page.innerText("#routing-result"), /준비 포함 5\.3초/);
  await page.check("#use-consensus");
  assert.ok(await page.isHidden("#cache-option"));
  assert.equal(await page.isChecked("#refresh-semantic"), false);
  assert.equal(await page.isChecked("#use-semantic"), false);
  assert.equal(await page.isChecked("#use-refined"), false);
  assert.equal(await page.isChecked("#use-spatial"), false);
  assert.equal(await page.locator("#art .learned-box").count(), 0);
  assert.equal(await page.isChecked("#use-detector"), false);
  assert.equal(await box.count(), 0);
  assert.equal(await page.isChecked("#use-pixel"), false);
  assert.equal(await page.isChecked("#use-surface"), false);
  assert.equal(await page.isChecked("#use-search"), false);
  assert.equal(await page.isChecked("#use-banner"), false);
  assert.equal(await page.isChecked("#use-fused"), false);
  assert.equal(await page.isChecked("#use-evidence"), false);
  assert.equal(await page.isChecked("#use-calibrated"), false);
  assert.equal(await page.isVisible("#routing-result summary"), false);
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
  // A short batch can be waiting while the 4B first pass is still in progress.
  Object.assign(partial.models[1], {
    id: "windowed",
    name: "Qwen 4B → 8B (짧게 모아 재검토)",
    first_done: 2,
    waiting: 2,
  });
  await page.reload();
  await page.waitForSelector("[data-route=windowed]");
  assert.match(await page.innerText(".queue-progress"), /8B 재검토 대기 2장/);
  Object.assign(partial.models[1], { id: "queued", name: queued.name });
  await page.reload();
  await page.waitForSelector("[data-route=queued]");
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

test("resident, immediate, queued, windowed, mapped and compact review distinguish switching, waits and RSS", async (t) => {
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
  const windowed = {
    ...queued,
    id: "windowed",
    name: "Qwen 4B → 8B (짧게 모아 재검토)",
    batch_wall_ms: 45320,
    reviewed: 2,
    error_precision: 50,
    load8_count: 2,
    reload4_count: 1,
    switch_total_ms: 6520,
    wait_mean_ms: 6510,
    wait_p90_ms: 13020,
    wait_max_ms: 13020,
    reviewed_mean_ms: 8660,
    reviewed_elapsed_mean_ms: 15170,
    reviewed_ready_mean_ms: 33000,
  };
  const mapped = {
    ...windowed,
    id: "mapped",
    name: "Qwen 4B → 8B (빠른 교체)",
    params: { load_mode: "mmap" },
    peak_mib: 1024,
    peak_rss_mib: 7424,
    switch_total_ms: 3340,
    load4_total_ms: 500,
    load8_total_ms: 2400,
    unload_total_ms: 440,
  };
  const compact = {
    ...mapped,
    id: "compact",
    name: compactName,
    params: { first_image_max_tokens: 320, review_image_max_tokens: 1024 },
  };
  const strategies = [token, lazy, queued];
  const all = [
    ...run.models,
    ...strategies,
    windowed,
    mapped,
    compact,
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
  assert.doesNotMatch(
    await page.innerText("[data-route=queued]"),
    /P90|평균 소요/,
  );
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
  assert.ok(await page.isHidden("#windowed-hint"));
  await page.locator("input[value=queued]").uncheck();
  assert.ok(await page.isHidden("#queued-hint"));
  await page.click("#cancel");
  // Compare the original full batch with shorter batches. A later 4B
  // prediction can finish past the target, while the last input need not wait.
  const batches = [queued, windowed];
  Object.assign(queued, {
    wait_p90_ms: 7310,
    wait_max_ms: 7310,
    reviewed_mean_ms: 8660,
    reviewed_elapsed_mean_ms: 15970,
    batch_wall_ms: 32500,
  });
  run.samples.forEach((s, i) => {
    const reviewed = i === 0 || i === 3;
    s.predictions.windowed = {
      ...run.samples[reviewed ? 2 : 1].predictions.queued,
      label: i === 3 ? "상세" : s.label,
      wait_ms: i === 0 ? 13020 : 0,
      ready_ms: [23000, 15200, 32000, 43000][i],
      review_batch_end: reviewed ? (i === 0 ? 2 : 4) : null,
    };
  });
  queued.peak_mib = 7034.08;
  windowed.peak_mib = 7030.26;
  run.models = batches;
  await page.reload();
  await page.waitForSelector("[data-route=windowed]");
  const memoryCells = page.locator('#summary td[data-title="최대 메모리"]');
  assert.deepEqual(await memoryCells.allTextContents(), [
    "6.87 GiB",
    "6.87 GiB",
  ]);
  assert.equal(
    await page.locator('#summary td.best[data-title="최대 메모리"]').count(),
    0,
  );
  const stats = await page.innerText("[data-route=windowed]");
  assert.match(stats, /짧게 모아 재검토/);
  assert.match(stats, /모델 교체 합계 6.52초/);
  assert.match(stats, /8B 시작 2회/);
  assert.match(stats, /평균 대기 6.51초/);
  assert.match(stats, /P90 13.02초/);
  assert.match(stats, /최대 13.02초/);
  assert.match(stats, /평균 소요 15.17초/);
  assert.match(stats, /전체 4장 45.32초/);
  assert.match(await page.innerText("[data-route=queued]"), /전체 4장 32.50초/);
  await page.click("#criteria");
  const criteria = await page.innerText("#info-body");
  assert.match(criteria, /4장이 되거나.*12초.*입력이 끝나면 먼저/);
  assert.match(criteria, /12초를 넘을 수 있습니다/);
  assert.match(criteria, /P90 대기\s+7.31초\s+13.02초/);
  assert.match(criteria, /평균 결과 시점\s+—\s+33.00초/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=reviewed]");
  assert.equal(await page.locator("#samples button:visible").count(), 3);
  await page.locator("#samples button:visible").first().click();
  assert.match(await details.last().innerText(), /별도 대기 13.02초/);
  assert.match(await details.last().innerText(), /총 2장을 판정한 뒤 재검토/);
  assert.match(await details.last().innerText(), /처리 \+ 대기 21.68초/);
  assert.match(await page.innerText("#predictions"), /실행 후 23.00초/);
  await page.click("#prev");
  assert.match(await details.last().innerText(), /별도 대기 0ms/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#windowed-hint"));
  await page.locator("input[value=windowed]").uncheck();
  assert.ok(await page.isHidden("#windowed-hint"));
  assert.ok(await page.isVisible("#queued-hint"));
  await page.click("#cancel");
  windowed.params = { window_max_reviews: 3, window_target_ms: 6000 };
  await page.reload();
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /3장이 되거나.*6초/);
  await page.keyboard.press("Escape");
  delete windowed.params;
  const memoryModes = [windowed, mapped];
  Object.assign(windowed, {
    params: { load_mode: "none" },
    peak_rss_mib: 7168,
    load4_total_ms: 1000,
    load8_total_ms: 5000,
    unload_total_ms: 520,
  });
  for (const s of run.samples) {
    s.predictions.windowed.peak_rss_mib = 7168;
    s.predictions.mapped = {
      ...s.predictions.windowed,
      peak_mib: 1024,
      peak_rss_mib: 7424,
    };
    s.predictions.compact = { ...s.predictions.mapped };
  }
  run.models = memoryModes;
  await page.reload();
  await page.waitForSelector("[data-route=mapped]");
  assert.match(await page.innerText("#rss-note"), /실제 상주 메모리.*더하지/);
  assert.equal(
    await page.locator('#summary .best[data-title="최대 물리 점유량"]').count(),
    0,
  );
  assert.deepEqual(
    await page.locator('#summary [data-title="최대 RSS"]').allTextContents(),
    ["7.00 GiB", "7.25 GiB"],
  );
  assert.match(
    await page.innerText("[data-route=mapped]"),
    /모델 교체 합계 3.34초/,
  );
  await page.click("#criteria");
  const mapping = await page.innerText("#info-body");
  assert.match(
    await page.innerText("[data-route=mapped] .switch-stages"),
    /4B 재시작 500ms/,
  );
  assert.match(
    await page.innerText("[data-route=windowed] .switch-stages"),
    /8B 시작 5.00초/,
  );
  assert.match(mapping, /--load-mode mmap/);
  assert.match(mapping, /4B 재시작 합계\s+1.00초\s+500ms/);
  assert.match(mapping, /8B 시작 합계\s+5.00초\s+2.40초/);
  assert.match(mapping, /종료 합계\s+520ms\s+440ms/);
  assert.match(mapping, /25ms/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=reviewed]");
  assert.equal(await page.locator("#samples button:visible").count(), 2);
  await page.locator("#samples button:visible").first().click();
  assert.match(await page.innerText("#predictions"), /최대 RSS 7.25 GiB/);
  assert.match(await details.last().innerText(), /별도 대기 13.02초/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#mapped-hint"));
  await page.locator("input[value=mapped]").uncheck();
  assert.ok(await page.isHidden("#mapped-hint"));
  await page.click("#cancel");
  const compactModes = [windowed, compact];
  run.models = compactModes;
  await page.reload();
  await page.waitForSelector("[data-route=compact]");
  assert.match(await page.innerText("#summary"), /4B 입력 축소/);
  assert.match(await page.innerText("[data-route=compact]"), /평균 대기 6.51초/);
  assert.match(await page.innerText("#rss-note"), /실제 상주 메모리/);
  await page.click("#criteria");
  const limits = await page.innerText("#info-body");
  assert.match(limits, /4B 입력 축소.*4장이 되거나.*12초/);
  assert.match(limits, /4B.*최대 320개.*8B.*최대 1,024개/s);
  assert.match(limits, /--load-mode mmap/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.locator("input[value=compact]").isChecked());
  assert.ok(await page.isVisible("#compact-hint"));
  assert.ok(await page.isHidden("#mapped-hint"));
  await page.click("#cancel");
  // Historical runs must describe their recorded limits, even if defaults change.
  compact.params.first_image_max_tokens = 384;
  await page.reload();
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /최대 384개/);
  await page.keyboard.press("Escape");
  compact.params.first_image_max_tokens = 320;
  for (const models of [strategies, batches, memoryModes, compactModes, all]) {
    run.models = models;
    await page.reload();
    await page.waitForSelector("#routing");
    assert.equal(
      await page.isVisible("#rss-note"),
      models.includes(mapped) || models.includes(compact),
    );
    for (const width of [1380, 1050, 970, 901, 601, 390, 320]) {
      await page.setViewportSize({ width, height: 960 });
      if (
        process.env.FRAMEPICK_TEST_SHOTS &&
        (models === batches || models === memoryModes) &&
        [1380, 320].includes(width)
      )
        await page.screenshot({
          path: path.join(
            process.env.FRAMEPICK_TEST_SHOTS,
            (models === batches ? "batches-" : "mapped-") + width + ".png",
          ),
        });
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

test("another comparison releases the controls without reloading the open results", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  page.setDefaultTimeout(2500);
  await page.clock.install();
  const previous = fixture("previous");
  previous.available_models = previous.models;
  previous.active_id = "in-progress";
  let reads = 0;
  let polls = 0;
  await page.route("**/*", (route) => {
    const { origin: host, pathname } = new URL(route.request().url());
    assert.equal(host, origin);
    if (pathname === base) return route.fulfill({ json: { runs: [previous] } });
    if (pathname === base + "/previous") {
      reads++;
      return route.fulfill({ json: previous });
    }
    if (pathname === base + "/active") {
      polls++;
      return route.fulfill({ json: { active_id: null } });
    }
    if (pathname.includes("/images/"))
      return route.fulfill({ path: path.join(web, "logo.svg") });
    return route.fulfill({ path: path.join(web, pathname) });
  });
  await page.goto(origin + "/compare.html?run=previous");
  await page.waitForSelector("#active");
  assert.ok(await page.isDisabled("#board"));
  assert.ok(await page.isHidden("#repeat"));
  await page.click('[data-filter="wrong"]');
  await page.clock.fastForward(5000);
  await page.waitForSelector("#repeat");
  assert.ok(await page.isEnabled("#board"));
  assert.ok(await page.isHidden("#active"));
  assert.equal(await page.getAttribute('[data-filter="wrong"]', "aria-pressed"), "true");
  await page.clock.fastForward(10000);
  assert.equal(polls, 1);
  assert.equal(reads, 1);
});

test("class-specific review explains high scores, fixes and regressions", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(3500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("high");
  const mapped = {
    ...report.models[0],
    id: "mapped",
    name: "Qwen 4B → 8B (빠른 교체)",
    threshold: 0.999,
    reviewed: 1,
    changed: 0,
    fixed: 0,
    regressed: 0,
    peak_rss_mib: 6656,
    wait_mean_ms: 10200,
    batch_wall_ms: 15230,
  };
  const calibrated = {
    ...mapped,
    id: "calibrated",
    name: "Qwen 4B → 8B (유형별 재검토)",
    params: { calibration_samples: 250, calibration_limits: "도구=0.9999, 랜딩=0.999995" },
    reviewed: 3,
    changed: 2,
    fixed: 1,
    regressed: 1,
    high_reviewed: 2,
    high_errors: 1,
    high_fixed: 1,
    high_regressed: 1,
    wait_mean_ms: 11000,
    batch_wall_ms: 23500,
  };
  report.models = [mapped, calibrated];
  report.available_models = report.models.map(({ id, name }) => ({
    id, name, ready: true,
  }));
  report.samples.forEach((s, i) => {
    const high = i < 2;
    const first = high ? "랜딩" : s.label;
    const p = {
      first,
      label: first,
      confidence: [0.99999, 0.99999499998, 0.6, 0.9999][i],
      reviewed: i === 2,
      ms: i === 2 ? 6000 : 1900,
      review_ms: i === 2 ? 4100 : null,
      wait_ms: i === 2 ? 10200 : 0,
      first_ms: 1900,
      peak_rss_mib: 6656,
      peak_mib: 1935,
    };
    s.predictions = {
      mapped: p,
      calibrated: {
        ...p,
        label: i === 0 ? "상세" : s.label,
        effective_threshold: high ? 0.999995 : i === 2 ? 0.999 : 0.9999,
        high_review: high,
        reviewed: high || p.reviewed,
        review_ms: high ? 4100 : p.review_ms,
        ms: high ? 6000 : p.ms,
        wait_ms: i === 3 ? 0 : 11000,
        review_batch_end: i === 3 ? null : 4,
      },
    };
  });
  await page.route("**/*", (route) => {
    const { origin: host, pathname } = new URL(route.request().url());
    assert.equal(host, origin);
    assert.equal(route.request().method(), "GET");
    if (pathname === base) return route.fulfill({ json: { runs: [report] } });
    if (pathname === base + "/high") return route.fulfill({ json: report });
    if (pathname.includes("/images/"))
      return route.fulfill({ path: path.join(web, "logo.svg") });
    return route.fulfill({ path: path.join(web, pathname) });
  });
  await page.goto(origin + "/compare.html");
  const summary = '[data-route="calibrated"]';
  await page.waitForSelector(summary);
  assert.match(await page.innerText("#summary"), /유형별 재검토/);
  assert.match(await page.innerText(summary), /재검토 평균 대기 11.00초/);
  assert.match(await page.innerText(summary), /전체 4장 23.50초/);
  assert.equal(await page.innerText("#calibrated-review-count"), "3 / 4장");
  const extra = await page.innerText(summary + " .high-reviews");
  assert.match(extra, /추가 재검토 2건/);
  assert.match(extra, /4B 오답 1건/);
  assert.match(extra, /8B가 바로잡은 답 1건/);
  assert.match(extra, /새 오답 1건/);
  assert.equal(await page.locator("[data-route=mapped] .high-reviews").count(), 0);
  await page.click("#criteria");
  const criteria = await page.innerText("#info-body");
  assert.match(criteria, /250장/);
  assert.match(criteria, /도구 99.99% · 랜딩 99.9995%/);
  assert.match(criteria, /유형별 재검토.*4장이 되거나.*12초/);
  assert.match(criteria, /--load-mode mmap/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  const box = page.locator("input[value=calibrated]");
  assert.ok(await box.isChecked());
  assert.ok(await page.isVisible("#calibrated-hint"));
  await box.uncheck();
  assert.ok(await page.isHidden("#calibrated-hint"));
  await page.click("#cancel");
  for (const width of [1310, 970, 601, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    assert.ok(
      await page.evaluate(() =>
        document.documentElement.scrollWidth <= innerWidth &&
        [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
          .every((e) => e.scrollWidth <= e.clientWidth + 1),
      ),
      "calibrated overflow at " + width,
    );
  }
  const highFilter = "[data-filter=high]";
  assert.equal(await page.innerText("[data-filter=reviewed] span"), "3");
  assert.equal(await page.innerText(highFilter + " span"), "2");
  await page.click(highFilter);
  const rows = page.locator("#samples button:visible");
  assert.equal(await rows.count(), 2);
  assert.match(await rows.first().innerText(), /8B 추가 재검토/);
  await page.fill("[type=search]", "news");
  assert.equal(await rows.count(), 1);
  assert.equal(await page.innerText(highFilter + " span"), "1");
  await rows.first().click();
  const detail = () => page.locator(".routing-detail").last().innerText();
  assert.match(await detail(), /99.9995% 미만.*기준 99.9995%/);
  assert.doesNotMatch(await detail(), /100%/);
  assert.match(await detail(), /추가 재검토.*99.9% 이상.*랜딩/);
  assert.match(await detail(), /8B 재검토 · 목록/);
  assert.match(await detail(), /별도 대기 11.00초/);
  await page.keyboard.press("Escape");
  await page.fill("[type=search]", "");
  await page.click("[data-filter=all]");
  await rows.last().click();
  assert.match(await detail(), /재검토 생략/);
  assert.doesNotMatch(await detail(), /추가 재검토/);
  assert.deepEqual(errors, []);
});

async function openLayerReport(page, report) {
  await page.route("**/*", (route) => {
    const { origin: host, pathname } = new URL(route.request().url());
    assert.equal(host, origin);
    assert.equal(route.request().method(), "GET");
    if (pathname === base) return route.fulfill({ json: { runs: [report] } });
    if (pathname === base + "/" + report.id) return route.fulfill({ json: report });
    if (pathname.includes("/images/"))
      return route.fulfill({
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500"><rect width="800" height="500" fill="white"/><rect x="200" y="50" width="400" height="200" fill="red"/></svg>',
      });
    return route.fulfill({ path: path.join(web, pathname) });
  });
  await page.goto(origin + "/compare.html");
}

test("evidence compares independent votes and only previews confirmed modal layers", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("evidence");
  report.models = [
    report.models[0],
    {
      ...report.models[1], id: "evidence", name: "Qwen 4B → 8B (근거 비교)",
      threshold: 0.999, reviewed: 3, changed: 1, fixed: 1, regressed: 0,
      high_reviewed: 2, high_errors: 1, high_fixed: 1, high_regressed: 0,
      disputed: 2, disputed_kept: 1, disputed_8b_correct: 1, disputed_correct: 1,
      modal_confirmed: 1, modal_correct: 0, evidence4_errors: 1,
      params: { calibration_samples: 250, calibration_limits: "랜딩=0.999995" },
    },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...modal } = modalEvidence;
  const details = [
    { ...modal, label: predicted },
    {
      first: "랜딩", label: "목록", reviewer: "목록", disputed: true, reviewed: true,
      high_review: true, confidence: 0.99999, effective_threshold: 0.999995,
      modal_box: modal.modal_box, modal_active: false, decision: "분류 기준 <img src=x>",
    },
    { first: "목록", label: "목록", reviewed: false, confidence: 0.99999 },
    {
      first: "도구", label: "도구", reviewed: true, confidence: 0.4,
      evidence4_failed: true, review_error: "8B 근거 확인 실패",
    },
  ];
  for (const [i, sample] of report.samples.entries()) {
    const p = details[i];
    sample.predictions = {
      model0: { label: p.label, ms: 2200 },
      evidence: { ...p, ms: 6100, peak_mib: 2160, peak_rss_mib: 5340 },
    };
  }
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=evidence]");
  assert.ok(await page.isHidden("[data-filter=banner]"));
  assert.match(await page.innerText("[data-route=evidence]"), /4B 유지 1건/);
  assert.match(await page.innerText("[data-route=evidence]"), /활성 모달 1건/);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /근거 비교.*모달 후보/);
  assert.match(await page.innerText("#info-body"), /576px.*1,024 × 624px/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  const option = page.locator("input[value=evidence]");
  assert.ok(await option.isChecked());
  assert.ok(await page.isVisible("#evidence-hint"));
  await option.uncheck();
  assert.ok(await page.isHidden("#evidence-hint"));
  await page.click("#cancel");
  for (const width of [1300, 920, 810, 601, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "evidence overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  assert.equal(await page.innerText("[data-filter=different] span"), "0");
  assert.equal(await page.innerText("[data-filter=high] span"), "2");
  await page.click("[data-filter=modal]");
  assert.equal(await rows.count(), 1);
  await page.click("[data-filter=disputed]");
  assert.equal(await rows.count(), 2);
  await rows.first().click();
  const detail = () => page.innerText("#predictions");
  assert.match(await detail(), /모달로 보이는 창/);
  assert.doesNotMatch(await detail(), /기준에는 못 미쳤습니다|8B 재검토 · 설정/);
  assert.ok((await detail()).includes(modal.cue4) && (await detail()).includes(modal.cue8));
  assert.ok((await detail()).includes(modal.decision));
  assert.deepEqual(await page.locator("#predictions dd strong").allTextContents(),
    ["설정", "로그인", "설정", "랜딩", "설정"]);
  const pixels = () => page.locator("#shot canvas").evaluate((c) => {
    const ctx = c.getContext("2d");
    const pixel = (x, y) => [...ctx.getImageData(x, y, 1, 1).data];
    return [c.width, c.height, pixel(0, 0), pixel(c.width / 2, c.height / 3)];
  });
  await page.click("[data-layer=modal]");
  assert.ok(await page.isHidden("#shot img"));
  assert.deepEqual(await pixels(), [400, 200, [255, 0, 0, 255], [255, 0, 0, 255]]);
  await page.click("[data-layer=background]");
  assert.deepEqual(await pixels(), [800, 500, [255, 255, 255, 255], [128, 128, 128, 255]]);
  for (const width of [320, 810, 1280]) {
    await page.setViewportSize({ width, height: 860 });
    assert.ok(await page.locator("#screen").evaluate((e) => e.scrollWidth <= e.clientWidth + 1),
      "screen overflow at " + width);
  }
  await page.click("[data-layer=original]");
  assert.ok(await page.isVisible("#shot img"));
  await page.click("[data-layer=modal]");
  await page.click("#next");
  assert.ok(await page.isHidden(".layer-picker"));
  assert.ok(await page.isVisible("#shot img"));
  assert.equal(await page.locator("#predictions img").count(), 0);
  assert.match(await detail(), /기준에는 못 미쳤습니다/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=all]");
  await rows.nth(2).click();
  assert.match(await detail(), /재검토 생략/);
  assert.equal(await page.locator(".review-evidence dd").count(), 2);
  await page.click("#next");
  assert.match(await detail(), /8B 근거 확인 실패/);
  assert.deepEqual(errors, []);
});

test("fused keeps separate previews, combines screen filters and shows the actual 8B input", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("fused");
  const baseModel = {
    ...report.models[0], threshold: 0.999, reviewed: 2, high_reviewed: 1,
    high_fixed: 0, high_regressed: 0, high_errors: 1, disputed: 2,
    disputed_kept: 1, disputed_8b_correct: 0, disputed_correct: 1,
    modal_confirmed: 2, modal_correct: 0,
  };
  report.models = [
    { ...baseModel, id: "evidence", name: "Qwen 4B → 8B (근거 비교)" },
    {
      ...baseModel, id: "fused", name: "Qwen 4B → 8B (통합 판정)", banner_count: 2,
      threshold: 0.998, reviewed: 3, high_reviewed: 2,
      params: { first_edge: 672, review_edge: 512, focus_width: 640, focus_height: 416 },
    },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const plain = { first: "목록", predicted: "목록", reviewed: false, confidence: 0.99999 };
  const compact = {
    ...fusedModal, review_view: "compact", review_edge: 512, modal_box: null,
    layer4: "banner", layer8: "page", modal_active: false, modal_trigger: false,
    is_banner: true, high_review: false, confidence: 0.96, predicted: "도구",
    review_reason: "배너 <img src=x>", decision: "본문의 입력을 우선했습니다.",
  };
  const inputs = [
    [modalEvidence, fusedModal], // One screen in both sets, different coordinates.
    [modalEvidence, { ...plain, is_banner: true, layer4: "banner" }],
    [plain, { ...fusedModal, reviewer: "도구", disputed: false, predicted: "도구", visual_layer: "banner" }],
    [plain, compact],
  ];
  function display({ predicted, ...fields }) {
    return { ...fields, label: predicted, ms: 3310, peak_mib: 2110, peak_rss_mib: 5420 };
  }
  report.samples.forEach((s, i) => {
    const [evidence, fused] = inputs[i];
    s.predictions = { evidence: display(evidence), fused: display(fused) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=fused]");
  assert.match(await page.innerText("[data-route=fused]"), /배너 2건/);
  assert.doesNotMatch(await page.innerText("[data-route=fused]"), /유형별|별도 관찰/);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /통합 판정.*한 번에/);
  assert.match(await page.innerText("#info-body"), /672px.*512px.*640 × 416px/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  const toggle = page.locator("input[value=fused]");
  assert.ok(await toggle.isChecked());
  assert.ok(await page.isVisible("#fused-hint"));
  await toggle.uncheck();
  assert.ok(await page.isHidden("#fused-hint"));
  await page.click("#cancel");
  for (const width of [1310, 930, 891, 890, 601, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "fused overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [kind, size] of [["high", 3], ["disputed", 3], ["banner", 2], ["modal", 3]]) {
    await page.click(`[data-filter=${kind}]`);
    assert.equal(await rows.count(), size);
    assert.equal(await page.innerText(`[data-filter=${kind}] span`), String(size));
  }
  await rows.first().click();
  const detail = () => page.innerText("[data-strategy=fused]");
  assert.match(await page.innerText("[data-strategy=evidence]"), /별도 관찰/);
  assert.match(await detail(), /긴 변 640px/);
  assert.match(await detail(), /추가 재검토.*모달 후보/);
  assert.doesNotMatch(await detail(), /별도 관찰|기준에는 못 미쳤습니다|4B 근거 확인/);
  const canvasSize = () => page.locator("#shot canvas").evaluate((el) => [el.width, el.height]);
  await page.click("[data-layer=modal]");
  assert.deepEqual(await canvasSize(), [400, 200]);
  await page.click("[data-method=fused]");
  assert.deepEqual(await canvasSize(), [200, 100]);
  assert.equal(await page.getAttribute("#predictions > :first-child", "data-strategy"), "fused");
  assert.ok(await page.isHidden("[data-layer=background]"));
  assert.match(await page.innerText("#shot"), /통합 판정 · 원본에서/);
  for (const width of [320, 700, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.locator("#screen").evaluate((e) => e.scrollWidth <= e.clientWidth + 1));
  }
  await page.click("[data-method=evidence]");
  assert.deepEqual(await canvasSize(), [400, 200]);
  assert.equal(await page.getAttribute("#predictions > :first-child", "data-strategy"), "evidence");
  assert.ok(await page.isVisible("[data-layer=background]"));
  await page.click("#next");
  assert.match(await page.innerText("#shot"), /근거 비교 · 영역 미리보기/);
  assert.match(await detail(), /재검토 생략/);
  assert.doesNotMatch(await detail(), /8B 입력/);
  await page.click("#next");
  assert.match(await page.innerText("#shot"), /통합 판정 · 영역 미리보기/);
  assert.match(await detail(), /화면 구조 · 배너 후보/);
  assert.doesNotMatch(await detail(), /배너 판정/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=banner]");
  await rows.last().click();
  assert.match(await detail(), /8B 입력 · 축소한 원본 · 긴 변 512px/);
  assert.equal(await page.locator("#predictions img").count(), 0);
  assert.ok(await page.isHidden(".layer-controls"));
  report.samples[3].predictions.fused.review_view = "trim";
  await page.reload();
  await page.click("[data-filter=banner]");
  await rows.last().click();
  assert.match(await detail(), /8B 입력 · 배너를 제외하고 축소한 본문 · 긴 변 512px/);
  assert.doesNotMatch(await detail(), /8B 입력 · 축소한 원본/);
  assert.deepEqual(errors, []);
});

test("banner separates OCR signals, concurrent time and queue limits from fused", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("banner");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 1, high_reviewed: 1,
    high_fixed: 0, high_regressed: 0, high_errors: 1, disputed: 1,
    disputed_kept: 0, disputed_8b_correct: 0, disputed_correct: 0,
    modal_confirmed: 1, modal_correct: 0, banner_count: 1,
  };
  report.models = [
    {
      ...model, id: "banner", name: "Qwen 4B → 8B (배너 판정)",
      params: { window_max_reviews: 3, window_target_ms: 8000 },
    },
    {
      ...model, id: "fused", name: "Qwen 4B → 8B (통합 판정)",
      params: { window_max_reviews: 4, window_target_ms: 12000 },
    },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...modal } = fusedModal;
  report.samples.forEach((s, i) => {
    const common = i === 0 ? { ...modal, label: predicted } :
      { first: s.label, label: s.label, confidence: 0.99999, reviewed: false, layer4: "page" };
    s.predictions = {
      fused: { ...common, is_banner: i === 1 },
      banner: {
        ...common, is_banner: i === 2, wait_guard: i === 0,
        banner_signal: ["notice", "none", "offer", "unavailable"][i],
        scan_ms: 120, scan_overlap_ms: 90,
      },
    };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=banner]");
  assert.match(await page.innerText("[data-route=banner]"), /기기 내 OCR/);
  assert.ok(await page.isHidden("[data-filter=openSearch]"));
  assert.doesNotMatch(await page.innerText("[data-route=fused]"), /OCR/);
  await page.click("#criteria");
  const description = await page.innerText("#info-body");
  assert.match(description, /‘배너 판정’은 대기 중인 화면이 3장이 되거나.*8초.*앞당깁니다/);
  assert.match(description, /‘통합 판정’에서는 대기 중인 화면이 4장이 되거나.*12초/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#banner-hint"));
  await page.locator("input[value=banner]").uncheck();
  assert.ok(await page.isHidden("#banner-hint"));
  await page.click("#cancel");
  assert.equal(await page.innerText("[data-filter=banner] span"), "2");
  await page.locator("#samples button").first().click();
  const detail = () => page.innerText("[data-strategy=banner]");
  assert.match(await detail(), /기기 내 OCR · 안내 문구/);
  assert.match(await detail(), /전체 120ms · 그중 4B와 동시 처리 90ms/);
  assert.match(await detail(), /재검토를 앞당겼습니다/);
  assert.doesNotMatch(await page.innerText("[data-strategy=fused]"), /OCR|앞당겼습니다/);
  await page.click("[data-method=fused]");
  assert.equal(await page.getAttribute("#predictions > :first-child", "data-strategy"), "fused");
  await page.click("[data-method=banner]");
  assert.equal(await page.getAttribute("#predictions > :first-child", "data-strategy"), "banner");
  await page.click("#next");
  assert.match(await detail(), /배너 문구 없음/);
  assert.doesNotMatch(await detail(), /앞당겼습니다/);
  await page.click("#next");
  assert.match(await detail(), /제안·홍보 문구/);
  await page.click("#next");
  assert.match(await detail(), /판독 불가/);
  assert.deepEqual(errors, []);
});

test("search separates open panels from inline fields and uncertain evidence", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("search");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 1, high_reviewed: 1, disputed: 1,
    modal_confirmed: 1, modal_correct: 0, banner_count: 0, wait_mean_ms: 2200,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "banner", name: "Qwen 4B → 8B (배너 판정)" },
    { ...model, id: "search", name: "Qwen 4B → 8B (검색창 판정)",
      params: { ...model.params, policy: "qwen-search-surface-v1" },
      search_active_count: 1, search_inline_count: 1, search_unknown_count: 2 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...panel } = searchModal;
  report.samples.forEach((s, i) => {
    const plain = { first: s.label, label: s.label, confidence: 0.99999, reviewed: false,
      layer4: "page", banner_signal: "none", scan_ms: 100, scan_overlap_ms: 95 };
    s.predictions = {
      banner: plain,
      search: i === 0 ? { ...panel, label: predicted } : {
        ...plain, search_state: i === 1 ? "inline" : "unknown",
        banner_signal: i === 3 ? "unavailable" : "none",
        search_signal: ["", "field", "none", "unavailable"][i],
      },
    };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=search]");
  const summary = await page.innerText("[data-route=search]");
  assert.ok(await page.isHidden("[data-filter=searchResults]"));
  for (const label of ["열린 검색창 1건", "일반 입력란 1건", "검색 미확인 2건", "재검토 평균 대기 2.20초"])
    assert.ok(summary.includes(label), label);
  assert.doesNotMatch(await page.innerText("[data-route=banner]"), /검색 미확인/);
  await page.click("#criteria");
  const criteria = await page.innerText("#info-body");
  assert.match(criteria, /‘검색창 판정’은 대기 중인 화면이 3장이 되거나.*8초/);
  assert.match(criteria, /실제 입력 포커스는 확인할 수 없습니다/);
  assert.match(criteria, /이 실행은 열린 검색을 모두 ‘기타’로 분류했습니다/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#search-hint"));
  await page.locator("input[value=search]").uncheck();
  assert.ok(await page.isHidden("#search-hint"));
  await page.click("#cancel");
  for (const width of [1310, 1221, 930, 891, 890, 601, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "search overflow at " + width);
  }
  const detail = () => page.innerText("[data-strategy=search]");
  const rows = page.locator("#samples button:visible");
  for (const [filter, n, text] of [
    ["openSearch", 1, /열린 검색창 · 추천·최근 검색/],
    ["inlineSearch", 1, /일반 입력란 · 화면 안에 입력란/],
    ["unknownSearch", 2, /검색창 상태를 판단할 단서가 부족/],
  ]) {
    await page.click(`[data-filter=${filter}]`);
    assert.equal(await rows.count(), n);
    await rows.first().click();
    assert.match(await detail(), text);
    assert.doesNotMatch(await page.innerText("[data-strategy=banner]"), /검색창|일반 입력란/);
    if (filter === "openSearch") {
      assert.equal(await page.innerText("[data-layer=modal]"), "검색창");
      await page.click("[data-layer=modal]");
      assert.ok(await page.isVisible('canvas[aria-label="검색창 판정 · 검색창 후보"]'));
    }
    if (n === 2) {
      await page.click("#next");
      assert.match(await detail(), /글자를 판독하지 못했습니다/);
    }
    await page.keyboard.press("Escape");
  }
  assert.deepEqual(errors, []);
});

test("surface counts open panels once, limits task filters to that mode and preserves independent votes", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("surface");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 2, high_reviewed: 2, disputed: 2,
    modal_confirmed: 2, modal_correct: 0, banner_count: 0, wait_mean_ms: 2200,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "search", name: "Qwen 4B → 8B (검색창 판정)",
      params: { ...model.params, policy: "qwen-search-surface-v2" },
      search_active_count: 2, search_inline_count: 1, search_unknown_count: 1 },
    { ...model, id: "surface", name: "Qwen 4B → 8B (검색창·작업 분리)",
      reviewed: 3, high_reviewed: 3, search_active_count: 3, search_inline_count: 1,
      search_unknown_count: 0, search_query_count: 1, search_results_count: 1 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const plain = { first: "도구", predicted: "도구", confidence: 0.99999,
    reviewed: false, layer4: "page", banner_signal: "none", scan_ms: 101, scan_overlap_ms: 95 };
  const inline = { ...plain, search_state: "inline", search_signal: "field" };
  const pairs = [
    [searchModal, resultPanel],
    [inline, { ...searchModal, surface_kind: "expanded", task_signal: "terms", search_task: "query" }],
    [{ ...plain, search_state: "unknown", search_signal: "none" },
      { ...resultPanel, predicted: "도구", reviewer: null, cue8: null, layer8: null, review_error: "응답 오류",
        disputed: false, modal_active: false, foreground: null, background: null,
        surface_kind: "dialog", task_signal: "unclear", search_task: "unknown", decision: "첫 판정 유지" }],
    [searchModal, { ...inline, surface_kind: "none", task_signal: "none", search_task: "unknown" }],
  ];
  report.samples.forEach((s, i) => {
    const [search, surface] = pairs[i];
    s.predictions = { search: display(search), surface: display(surface) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=surface]");
  assert.ok(await page.isHidden("[data-filter=pixelPanel]"));
  const summary = await page.innerText("[data-route=surface]");
  for (const text of ["열린 검색창 3건", "일반 입력란 1건", "검색어 입력 1건", "결과 탐색 1건", "작업 미확인 1건"])
    assert.ok(summary.includes(text), text);
  assert.doesNotMatch(await page.innerText("[data-route=search]"), /결과 탐색 1건/);
  await page.click("#criteria");
  const criteria = await page.innerText("#info-body");
  assert.match(criteria, /‘검색창·작업 분리’는 대기 중인 화면이 3장이 되거나.*8초/);
  assert.match(criteria, /두 방식 중 한쪽에서만/);
  assert.match(criteria, /8B가 ‘목록’으로 판단하고/);
  assert.match(criteria, /검색어만 보이거나 비어 있으면/);
  assert.doesNotMatch(criteria, /열린 검색을 모두 ‘기타’/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#surface-hint"));
  await page.locator("input[value=surface]").uncheck();
  assert.ok(await page.isHidden("#surface-hint"));
  await page.click("#cancel");
  for (const width of [1410, 1221, 930, 891, 890, 601, 600, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "surface overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count, clue] of [
    ["openSearch", 4], ["inlineSearch", 2], ["unknownSearch", 1],
    ["searchQuery", 1, /검색창 형태 · 확장 영역/],
    ["searchUnresolved", 1, /검색 작업 · 작업 미확인/],
    ["searchResults", 1, /검색창 형태 · 측면 패널/],
  ]) {
    await page.click(`[data-filter=${filter}]`);
    assert.equal(await rows.count(), count, filter);
    if (!clue) continue;
    await rows.first().click();
    assert.match(await page.innerText("[data-strategy=surface]"), clue);
    assert.doesNotMatch(await page.innerText("[data-strategy=search]"), /검색창 형태 ·/);
    if (filter === "searchResults") {
      await page.click("[data-method=surface]");
      await page.click("[data-layer=modal]");
      assert.ok(await page.isVisible('canvas[aria-label="검색창·작업 분리 · 검색창 후보"]'));
      assert.deepEqual(await page.locator("[data-strategy=surface] dd strong").allTextContents(),
        ["도구", "설정", "목록", "도구", "목록"]);
      await page.click("[data-method=search]");
      assert.ok(await page.isVisible('canvas[aria-label="검색창 판정 · 검색창 후보"]'));
    }
    await page.keyboard.press("Escape");
  }
  assert.deepEqual(errors, []);
});

test("pixel distinguishes panel evidence from icons and fields when text is unavailable", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("pixel");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 2, high_reviewed: 2, disputed: 2,
    modal_confirmed: 2, modal_correct: 0, banner_count: 0, wait_mean_ms: 2200,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "surface", name: "Qwen 4B → 8B (검색창·작업 분리)",
      search_active_count: 2, search_inline_count: 1, search_unknown_count: 1,
      search_query_count: 1, search_results_count: 1 },
    { ...model, id: "pixel", name: "Qwen 4B → 8B (아이콘·입력 영역 탐지)",
      reviewed: 3, high_reviewed: 3, search_active_count: 3, search_inline_count: 1,
      search_unknown_count: 0, search_query_count: 2, search_results_count: 1,
      pixel_icon_count: 3, pixel_field_count: 3, pixel_active_count: 2, pixel_total_ms: 10 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const inline = { first: "도구", predicted: "도구", confidence: 0.99999,
    reviewed: false, layer4: "page", banner_signal: "none", scan_ms: 101, scan_overlap_ms: 95,
    search_state: "inline", search_signal: "field", surface_kind: "none", task_signal: "none",
    search_task: "unknown" };
  const terms = { ...searchModal, surface_kind: "expanded", task_signal: "terms", search_task: "query" };
  const pairs = [
    [terms, visualSearch],
    [{ ...inline, search_state: "unknown", search_signal: "none" },
      { ...resultPanel, pixel_icon: false, pixel_field: true, pixel_cue: "drawer" }],
    [resultPanel, { ...terms, pixel_icon: true, pixel_field: false, pixel_cue: "none" }],
    [inline, { ...inline, pixel_icon: true, pixel_field: true, pixel_cue: "none" }],
  ];
  report.samples.forEach((s, i) => {
    const [surface, pixel] = pairs[i];
    s.predictions = { surface: display(surface), pixel: display({ ...pixel, pixel_ms: 2.5 }) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=pixel]");
  assert.ok(await page.isHidden("[data-filter=regionUsed]"));
  const summary = await page.innerText("[data-route=pixel]");
  for (const label of ["열린 검색창 3건", "검색어 입력 2건", "결과 탐색 1건", "돋보기 3건",
    "입력란 윤곽 3건", "이미지로 확인한 열린 창 2건", "이미지 탐지 합계 10ms"])
    assert.ok(summary.includes(label), label);
  assert.doesNotMatch(await page.innerText("[data-route=surface]"), /이미지 탐지|돋보기/);
  await page.click("#criteria");
  const criteria = await page.innerText("#info-body");
  assert.match(criteria, /‘아이콘·입력 영역 탐지’는 대기 중인 화면이 3장이 되거나.*8초/);
  assert.match(criteria, /이미지 탐지 시간은 문자·이미지 분석 시간에 포함됩니다/);
  assert.match(criteria, /실제 입력 포커스는 확인할 수 없습니다/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#pixel-hint"));
  await page.locator("input[value=pixel]").uncheck();
  assert.ok(await page.isHidden("#pixel-hint"));
  await page.click("#cancel");
  for (const width of [1410, 1221, 930, 891, 890, 601, 600, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "pixel overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count] of [
    ["openSearch", 3], ["inlineSearch", 1], ["unknownSearch", 1],
    ["searchQuery", 2], ["searchResults", 2], ["searchUnresolved", 0],
    ["pixelIcon", 3], ["pixelField", 3], ["pixelPanel", 2],
  ]) {
    await page.click(`[data-filter=${filter}]`);
    assert.equal(await rows.count(), count, filter);
    assert.equal(await page.innerText(`[data-filter=${filter}] span`), String(count));
  }
  await rows.first().click();
  const detail = () => page.innerText("[data-strategy=pixel]");
  assert.match(await detail(), /글자 없이 열린 창 확인 · 배경 가림 또는 영역 경계/);
  assert.match(await detail(), /문자·이미지 분석 163ms · 그중 4B와 동시 처리 111ms/);
  assert.match(await detail(), /기기 내 OCR · 판독 불가/);
  assert.doesNotMatch(await page.innerText("[data-strategy=surface]"), /이미지 단서|이미지 탐지/);
  await page.click("[data-method=pixel]");
  await page.click("[data-layer=modal]");
  assert.ok(await page.isVisible('canvas[aria-label="아이콘·입력 영역 탐지 · 검색창 후보"]'));
  assert.ok(await page.evaluate(() =>
    [...document.querySelectorAll("#screen,.canvas,.layer-controls,.layer-methods,#predictions")]
      .every((e) => e.scrollWidth <= e.clientWidth + 1),
  ), "mobile pixel detail overflow");
  await page.click("#next");
  assert.match(await detail(), /글자 없이 열린 창 확인 · 측면 패널 경계/);
  assert.match(await detail(), /검색 작업 · 결과 탐색/);
  assert.doesNotMatch(await detail(), /돋보기/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=pixelIcon]");
  await rows.last().click();
  assert.match(await detail(), /이미지 단서 · 돋보기 · 입력란 윤곽/);
  assert.match(await detail(), /이미지만으로 열린 창 미확인/);
  assert.doesNotMatch(await detail(), /검색 작업 ·|글자 없이 열린 창 확인/);
  assert.deepEqual(errors, []);
});

test("detector shows learned boxes for adopted and ignored proposals independently from source pixels", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("detector");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 1, high_reviewed: 1, disputed: 1,
    search_active_count: 1, search_inline_count: 1, search_unknown_count: 2,
    search_query_count: 1, search_results_count: 0, pixel_field_count: 2,
    pixel_icon_count: 1, pixel_active_count: 1, pixel_total_ms: 10,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "pixel", name: "Qwen 4B → 8B (아이콘·입력 영역 탐지)" },
    { ...model, id: "detector", name: "Qwen 4B → 8B (학습형 영역 탐지)",
      reviewed: 2,
      region_search_count: 2, region_banner_count: 1, region_used_count: 2, region_total_ms: 19,
      pixel_active_count: 0, pixel_field_count: 1, pixel_icon_count: 0 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const other = {
    first: "도구", predicted: "도구", confidence: 0.99999, reviewed: false, layer4: "page",
    banner_signal: "none", scan_ms: 101, scan_overlap_ms: 95, search_state: "unknown",
    search_signal: "none", surface_kind: "none", task_signal: "none", search_task: "unknown",
    pixel_icon: false, pixel_field: false, pixel_cue: "none", pixel_ms: 2.5,
  };
  const inline = { ...other, pixel_field: true, search_state: "inline", search_signal: "field" };
  const pairs = [
    [visualSearch, detectedSearch],
    [other, { ...other, region_kind: "banner", region_box: [0, 0.7, 1, 0.3],
      region_score: 0.858, region_used: true, is_banner: true, visual_layer: "banner",
      reviewed: true, reviewer: "도구", confidence: 0.8, review_view: "focus", review_edge: 768 }],
    [inline, { ...inline, region_kind: "search", region_box: [0.6, 0, 0.4, 1],
      region_score: 0.62, region_used: false }],
    [other, { ...other, region_kind: "none", region_box: null, region_score: 0, region_used: false }],
  ];
  report.samples.forEach((s, i) => {
    const [pixel, detector] = pairs[i];
    s.predictions = { pixel: display(pixel), detector: display({ ...detector, region_ms: 4.75 }) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=detector]");
  assert.ok(await page.isHidden("[data-filter=fieldBox]"));
  const summary = await page.innerText("[data-route=detector]");
  for (const label of ["검색창 후보 2건", "배너 후보 1건", "후보 채택 2건", "영역 탐지 합계 19ms"])
    assert.ok(summary.includes(label), label);
  assert.doesNotMatch(await page.innerText("[data-route=pixel]"), /후보 채택|영역 탐지 합계/);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /후보가 없으면 두 필터 모두에서 제외/);
  assert.match(await page.innerText("#info-body"), /원본과 확대 영역을 합친 이미지\(긴 변 768px\)/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#detector-hint"));
  await page.locator("input[value=detector]").uncheck();
  assert.ok(await page.isHidden("#detector-hint"));
  await page.click("#cancel");
  for (const width of [1200, 850, 601, 501, 430, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "detector overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count] of [
    ["pixelPanel", 1], ["pixelField", 2], ["searchQuery", 1], ["regionBanner", 1],
    ["regionIgnored", 1], ["regionUsed", 2], ["regionSearch", 2], ["all", 4],
  ]) {
    await page.click("[data-filter=" + filter + "]");
    assert.equal(await rows.count(), count, filter);
    assert.equal(await page.innerText("[data-filter=" + filter + "] span"), String(count));
  }
  await rows.first().click();
  const detail = () => page.innerText("[data-strategy=detector]");
  const canvas = page.locator("#shot canvas");
  await page.waitForSelector("canvas[aria-label='학습형 영역 탐지 · 검색창 후보 · 채택']");
  assert.match(await detail(), /왼쪽 25% · 위 10% · 너비 50% · 높이 40%/);
  assert.match(await detail(), /학습형 탐지로 보완/);
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [800, 500]);
  await page.click("[data-layer=modal]");
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [400, 200]);
  assert.match(await detail(), /원본과 확대한 검색창 영역을 합친 이미지/);
  await page.click("[data-method=pixel]");
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [200, 100]);
  assert.ok(await page.isHidden("[data-layer=region]"));
  await page.click("[data-method=detector]");
  assert.ok(await page.isVisible("[data-layer=region]"));
  assert.ok(await page.evaluate(() =>
    [...document.querySelectorAll("#screen,.canvas,.layer-controls,.layer-methods,#predictions")]
      .every((e) => e.scrollWidth <= e.clientWidth + 1),
  ), "mobile detector detail overflow");
  await page.click("#next");
  await page.waitForSelector("canvas[aria-label='학습형 영역 탐지 · 배너 후보 · 채택']");
  assert.match(await detail(), /8B 입력 · 축소한 원본과 확대한 배너 영역을 합친 이미지 · 긴 변 768px/);
  assert.doesNotMatch(await detail(), /배너를 제외|창 후보를 합친/);
  await page.getByRole("button", { name: "영역 확대" }).click();
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [800, 150]);
  assert.match(await page.innerText("#shot small[role=status]"), /채택한 배너 영역을 확대/);
  await page.click("[data-layer=original]");
  assert.ok(await canvas.isHidden());
  await page.click("[data-layer=region]");
  assert.match(await detail(), /배너 후보 · 채택/);
  await page.click("#next");
  await page.waitForSelector("canvas[aria-label='학습형 영역 탐지 · 검색창 후보 · 미채택']");
  assert.ok(await page.isHidden("[data-layer=modal]"));
  assert.match(await detail(), /일반 입력란/);
  assert.match(await page.innerText("#shot small[role=status]"), /점선/);
  assert.ok(await canvas.evaluate((c) => c.getContext("2d").getLineDash().length > 0));
  await page.click("#next");
  assert.match(await detail(), /학습형 영역 탐지 · 후보 없음/);
  assert.ok(await page.isHidden(".layer-controls"));
  assert.deepEqual(errors, []);
});

test("spatial distinguishes the adopted candidate from the actual crop and preserves context", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("spatial");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 3, high_reviewed: 2, disputed: 2,
    search_active_count: 2, search_inline_count: 0, search_unknown_count: 2,
    search_query_count: 2, search_results_count: 0, pixel_field_count: 0,
    pixel_icon_count: 0, pixel_active_count: 0, pixel_total_ms: 10,
    region_search_count: 2, region_banner_count: 1, region_used_count: 2, region_total_ms: 19,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "detector", name: "Qwen 4B → 8B (학습형 영역 탐지)" },
    { ...model, id: "spatial", name: "Qwen 4B → 8B (영역 관계·선택 확대)",
      search_query_count: 1, search_results_count: 1,
      field_count: 2, result_count: 1, detail_count: 1, context_count: 2 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const other = {
    first: "도구", predicted: "도구", confidence: 0.99999, reviewed: false, layer4: "page",
    banner_signal: "none", scan_ms: 101, scan_overlap_ms: 95, search_state: "unknown",
    search_signal: "none", surface_kind: "none", task_signal: "none", search_task: "unknown",
    pixel_icon: false, pixel_field: false, pixel_cue: "none", pixel_ms: 2.5,
    region_kind: "none", region_score: 0, region_ms: 4.75, region_used: false,
  };
  const banner = { ...other, region_kind: "banner", region_box: [0, 0.7, 1, 0.3],
    region_score: 0.858, is_banner: true, visual_layer: "banner", reviewed: true,
    reviewer: "도구", confidence: 0.8, review_view: "trim", review_edge: 576 };
  const context = { focus_reason: "context", review_view: "compact", review_edge: 576 };
  const absent = { field_box: null, result_box: null, field_score: 0, relation_score: 0 };
  const pairs = [
    [detectedSearch, spatialResult],
    [detectedSearch, { ...detectedSearch, ...context, ...absent,
      field_box: spatialResult.field_box, field_score: 0.783 }],
    [banner, { ...banner, ...context, ...absent, region_used: true }],
    [other, { ...other, ...absent, focus_reason: "skip" }],
  ];
  report.samples.forEach((s, i) => {
    const [detector, spatial] = pairs[i];
    s.predictions = { detector: display(detector), spatial: display(spatial) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=spatial]");
  const summary = await page.innerText("[data-route=spatial]");
  for (const label of ["입력란 위치 2건", "결과 위치 1건", "확대 재검토 1건", "원본 축소 2건"])
    assert.ok(summary.includes(label), label);
  assert.doesNotMatch(await page.innerText("[data-route=detector]"), /입력란 위치|원본 축소/);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /후보를 채택해도 확대하지 않을 수/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#spatial-hint"));
  await page.locator("input[value=spatial]").uncheck();
  assert.ok(await page.isHidden("#spatial-hint"));
  await page.click("#cancel");
  for (const width of [1430, 1221, 930, 901, 890, 601, 600, 501, 430, 390, 320]) {
    await page.setViewportSize({ width, height: 850 });
    assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1),
    ), "spatial overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count] of [
    ["fieldBox", 2], ["resultBox", 1], ["detail", 1], ["context", 2], ["skip", 1],
    ["regionIgnored", 2], ["regionUsed", 3], ["openSearch", 2], ["all", 4],
  ]) {
    await page.click("[data-filter=" + filter + "]");
    assert.equal(await rows.count(), count, filter);
    assert.equal(await page.innerText("[data-filter=" + filter + "] span"), String(count));
  }
  await rows.first().click();
  const detail = () => page.innerText("[data-strategy=spatial]");
  const canvas = page.locator("#shot canvas");
  await page.waitForSelector("canvas[aria-label='영역 관계·선택 확대 · 검색창 후보 · 미채택']");
  assert.match(await detail(), /입력란 위치 확인 · 결과 위치 확인/);
  assert.match(await detail(), /선택한 영역의 확대 이미지 · 긴 변 768px/);
  for (const [layer, name] of [["field", "입력란 위치"], ["result", "결과 위치"]]) {
    await page.click("[data-layer=" + layer + "]");
    assert.equal(await canvas.getAttribute("aria-label"), "영역 관계·선택 확대 · " + name);
    assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [800, 500]);
  }
  await page.click("[data-layer=modal]");
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [200, 100]);
  await page.click("[data-method=detector]");
  assert.ok(await page.isHidden("[data-layer=field]"));
  await page.click("[data-layer=modal]");
  assert.deepEqual(await canvas.evaluate((c) => [c.width, c.height]), [400, 200]);
  await page.click("[data-method=spatial]");
  assert.ok(await page.evaluate(() =>
    [...document.querySelectorAll("#screen,.canvas,.layer-controls,.layer-picker,#predictions")]
      .every((e) => e.scrollWidth <= e.clientWidth + 1),
  ), "mobile spatial detail overflow");
  await page.click("#next");
  await page.waitForSelector("canvas[aria-label='영역 관계·선택 확대 · 검색창 후보 · 채택']");
  assert.ok(await page.isVisible("[data-layer=field]"));
  assert.ok(await page.isHidden("[data-layer=result]"));
  assert.ok(await page.isHidden("[data-layer=modal]"));
  assert.match(await detail(), /원본 축소/);
  await page.click("#next");
  await page.waitForSelector("canvas[aria-label='영역 관계·선택 확대 · 배너 후보 · 채택']");
  assert.match(await detail(), /8B 입력 · 축소한 원본 · 긴 변 576px/);
  assert.doesNotMatch(await detail(), /배너를 제외/);
  await page.click("#next");
  assert.match(await detail(), /선택 확대 · 재검토 생략/);
  assert.ok(await page.isHidden(".layer-controls"));
  assert.deepEqual(errors, []);
});

test("refined keeps region evidence independent of arbitration and filters actual changes", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("refined");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 3, high_reviewed: 2, disputed: 2,
    field_count: 2, result_count: 1, detail_count: 1, context_count: 2,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
  };
  report.models = [
    { ...model, id: "spatial", name: "Qwen 4B → 8B (영역 관계·선택 확대)" },
    { ...model, id: "refined", name: "Qwen 4B → 8B (영역 보정·판정 조정)",
      adjusted_count: 2, conflict_count: 2, conflict_changed: 1, conflict_fixed: 1, conflict_lost: 0 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const plain = {
    first: "도구", predicted: "도구", reviewed: false, focus_reason: "skip",
    search_state: "unknown", region_kind: "none", region_used: false,
  };
  const context = { focus_reason: "context", review_view: "compact", review_edge: 576 };
  const pairs = [
    [spatialResult, { ...refinedResult, reviewer: "랜딩", predicted: "랜딩" }],
    [{ ...detectedSearch, ...context }, { ...refinedResult, ...context, result_box: null,
      conflict_choice: "keep", conflict_score: 0, box_adjusted: false, pre_box: spatialResult.region_box, predicted: "목록" }],
    [{ ...spatialResult, ...context, result_box: null }, { ...plain, ...context, reviewed: true,
      reviewer: "도구", conflict_choice: "agree", conflict_score: null, pre_conflict: "도구",
      box_adjusted: true, pre_box: [0, 0.8, 1, 0.2], region_kind: "banner", region_box: [0, 0.9, 1, 0.1] }],
    [plain, { ...plain, box_adjusted: false, conflict_score: null,
      pre_conflict: "도구", conflict_choice: "skip" }],
  ];
  report.samples.forEach((s, i) => {
    const [spatial, refined] = pairs[i];
    s.predictions = { spatial: display(spatial), refined: display(refined) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=refined]");
  const summary = await page.innerText("[data-route=refined]");
  for (const text of ["입력란 위치 2건", "경계 보정 2건", "후보 비교 2건", "유형 조정 1건", "조정으로 바로잡은 답 1건", "조정으로 생긴 오답 0건"])
    assert.ok(summary.includes(text), text);
  assert.doesNotMatch(await page.innerText("[data-route=spatial]"), /경계 보정|유형 조정/);
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /조정 전/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#refined-hint"));
  await page.locator("input[value=refined]").uncheck();
  assert.ok(await page.isHidden("#refined-hint"));
  await page.click("#cancel");
  for (const width of [1430, 901, 601, 390, 320]) {
    await page.setViewportSize({ width, height: 820 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1)), "refined overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count] of [
    ["fieldBox", 3], ["resultBox", 1], ["detail", 1], ["context", 2],
    ["boxAdjusted", 2], ["conflictChanged", 1], ["all", 4],
  ]) {
    await page.click("[data-filter=" + filter + "]");
    assert.equal(await rows.count(), count, filter);
    assert.equal(await page.innerText("[data-filter=" + filter + "] span"), String(count));
  }
  const detail = () => page.innerText("[data-strategy=refined]");
  await rows.first().click();
  await page.waitForSelector("canvas[aria-label='영역 보정·판정 조정 · 검색창 후보 · 미채택']");
  assert.match(await detail(), /8B 선택 · 후보 점수 0.723/);
  assert.match(await detail(), /검색 작업 · 결과 탐색/);
  assert.deepEqual(await page.locator("[data-strategy=refined] dd strong").allTextContents(),
    ["도구", "랜딩", "목록", "도구", "목록", "랜딩"]);
  assert.equal(await page.innerText("[data-layer=region]"), "보정 후");
  await page.click("[data-layer=pre]");
  assert.equal(await page.getAttribute("#shot canvas", "aria-label"), "영역 보정·판정 조정 · 검색창 후보 · 보정 전");
  await page.click("[data-layer=result]");
  assert.equal(await page.getAttribute("#shot canvas", "aria-label"), "영역 보정·판정 조정 · 결과 위치");
  await page.click("[data-method=spatial]");
  assert.ok(await page.isHidden("[data-layer=pre]"));
  assert.doesNotMatch(await page.innerText("[data-strategy=spatial]"), /조정 전/);
  await page.click("[data-method=refined]");
  assert.ok(await page.evaluate(() =>
    [...document.querySelectorAll("#screen,.canvas,.layer-controls,.layer-picker,#predictions")]
      .every((e) => e.scrollWidth <= e.clientWidth + 1)), "refined mobile detail overflow");
  await page.click("#next");
  assert.match(await detail(), /조정 전 판정 유지 · 후보 점수 0/);
  await page.click("#next");
  assert.match(await detail(), /판정 일치/);
  assert.doesNotMatch(await detail(), /후보 점수/);
  await page.click("#next");
  assert.match(await detail(), /조정 생략/);
  assert.doesNotMatch(await detail(), /후보 점수/);
  assert.deepEqual(errors, []);
});

test("semantic separates retry changes from arbitration and shows failed attempts", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("semantic");
  const model = {
    ...report.models[0], threshold: 0.998, reviewed: 4, high_reviewed: 2, disputed: 4,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
    adjusted_count: 4, conflict_count: 4, conflict_changed: 1, conflict_fixed: 0, conflict_lost: 1,
  };
  report.models = [
    { ...model, id: "refined", name: "Qwen 4B → 8B (영역 보정·판정 조정)", conflict_changed: 0, conflict_lost: 0 },
    { ...model, id: "semantic", name: "Qwen 4B → 8B (UI 의미·추가 확인)",
      retry_count: 3, retry_changed: 1, retry_fixed: 1, retry_lost: 0, retry_total_ms: 3720, retry_failed: 1, element_total_ms: 16 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const keep = { ...refinedResult, predicted: "목록", conflict_choice: "keep" };
  const retained = { ...semanticResult, pre_retry: "목록", conflict_choice: "keep",
    element_role: "background", retry_reason: "low_support", retry_status: "kept", retry_ms: 1200 };
  const cases = [
    retained, semanticResult,
    { ...retained, retry_ms: 320, retry_reason: "weak_consensus", retry_status: "failed", retry_label: null, retry_action: null },
    { ...retained, retry_ms: 0, retry_reason: "none", retry_status: "skip", retry_label: null, retry_action: null },
  ];
  report.samples.forEach((s, i) => {
    s.predictions = { refined: display(keep), semantic: display(cases[i]) };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=semantic]");
  const summary = await page.innerText("[data-route=semantic]");
  for (const text of ["유형 조정 1건", "8B 추가 확인 3건", "추가 확인으로 변경 1건",
    "추가 확인으로 바로잡은 답 1건", "추가 확인으로 생긴 오답 0건", "추가 확인 실패 1건"])
    assert.ok(summary.includes(text), text);
  assert.doesNotMatch(await page.innerText("[data-route=refined]"), /8B 추가 확인/);
  await page.click("#repeat");
  assert.ok(await page.isVisible("#semantic-hint"));
  await page.locator("input[value=semantic]").uncheck();
  assert.ok(await page.isHidden("#semantic-hint"));
  await page.click("#cancel");
  for (const width of [1430, 901, 601, 390, 320]) {
    await page.setViewportSize({ width, height: 820 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1)), "semantic overflow at " + width);
  }
  const rows = page.locator("#samples button:visible");
  for (const [filter, count] of [
    ["boxAdjusted", 4], ["conflictChanged", 1], ["retryChanged", 1], ["retry", 3], ["all", 4],
  ]) {
    await page.click("[data-filter=" + filter + "]");
    assert.equal(await rows.count(), count, filter);
    assert.equal(await page.innerText("[data-filter=" + filter + "] span"), String(count));
  }
  const detail = () => page.innerText("[data-strategy=semantic]");
  await rows.first().click();
  await page.waitForSelector("[data-strategy=semantic]");
  assert.match(await detail(), /기존 판정 유지/);
  await page.click("#next");
  assert.match(await detail(), /요소 역할 · 검색 결과/);
  assert.match(await detail(), /8B 추가 확인 · 유형 변경/);
  assert.match(await detail(), /요소 역할과 유형이 다름/);
  assert.match(await detail(), /후보 부족 점수 0\.018/);
  assert.match(await detail(), /확인한 작업 · 항목 탐색/);
  assert.deepEqual(await page.locator("[data-strategy=semantic] dd strong").allTextContents(),
    ["도구", "설정", "목록", "도구", "목록", "설정", "목록", "목록"]);
  assert.ok(await page.evaluate(() =>
    [...document.querySelectorAll("#screen,.canvas,.layer-controls,.layer-picker,#predictions")]
      .every((e) => e.scrollWidth <= e.clientWidth + 1)), "semantic mobile detail overflow");
  await page.click("#next");
  assert.match(await detail(), /응답 실패/);
  await page.click("#next");
  assert.match(await detail(), /8B 추가 확인 · 생략/);
  assert.doesNotMatch(await detail(), /추가 응답/);
  assert.deepEqual(errors, []);
});

test("utility compares 4B routing gains with time and pools retries across independent models", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("utility");
  const common = {
    ...report.models[0], threshold: 0.998, reviewed: 3,
    params: { window_max_reviews: 3, window_target_ms: 8000 },
    retry_count: 1, retry_changed: 1, retry_fixed: 1, retry_lost: 0, retry_failed: 0,
  };
  report.models = [
    { ...common, id: "semantic", name: "Qwen 4B → 8B (UI 의미·추가 확인)" },
    { ...common, id: "utility", name: "Qwen 4B → 8B (오류 예측·비용 고려)",
      promoted_count: 1, saved_count: 1, error_brier: 0.147, error_risk_mean: 0.251 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const display = ({ predicted, ...p }) => ({ ...p, label: predicted });
  const skip = { retry_status: "skip", retry_ms: 0, retry_action: null, retry_reason: "none",
    retry_label: null, retry_evidence: null, pre_retry: "목록" };
  report.samples.forEach((s, i) => {
    s.predictions = {
      semantic: display({ ...semanticResult, ...(i === 1 ? {} : skip) }),
      utility: display({ ...utilityResult, ...(i === 0 ? {} : skip),
        route_kind: ["promote", "save", "keep", "protect"][i], reviewed: i !== 1 }),
    };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=utility]");
  const summary = await page.innerText("[data-route=utility]");
  for (const value of ["재검토 추가 1건", "재검토 제외 1건", "브라이어 점수 0.147", "4B 평균 오답 예측 25.1%"])
    assert.ok(summary.includes(value), value);
  for (const width of [1430, 901, 601, 390, 320]) {
    await page.setViewportSize({ width, height: 820 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("#filters-bar,#filters-bar button,.route-summary,#samples button")]
        .every((e) => e.scrollWidth <= e.clientWidth + 1)), "utility overflow at " + width);
  }
  for (const [id, n] of [["retryChanged", 2], ["retry", 2], ["save", 1], ["promote", 1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n);
  }
  await page.locator("#samples button:visible").first().click();
  await page.waitForSelector("[data-strategy=utility]");
  const detail = await page.innerText("[data-strategy=utility]");
  for (const text of ["4B 오답 예측 · 71.7%", "예상 정답률 변화 +13.3%p", "예상 시간 5.22초", "추가 확인 단서 · 검색 결과 항목"])
    assert.ok(detail.includes(text), text);
  assert.deepEqual(errors, []);
});

test("focus separates the foreground crop, reversal check and conditional extra question", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(3500);
  const report = fixture("focus");
  report.models = [{ ...report.models[0], id: "focus", name: "Qwen 4B → 8B (창 내부·변경 근거)",
    threshold: 0.998, reviewed: 4, interior_count: 1, guard_fixed: 1, guard_lost: 0, repriced_skips: 1,
    detail_count: 1, context_count: 3,
    params: { window_max_reviews: 3, window_target_ms: 8000 } }];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  report.samples.forEach((s, i) => {
    const { predicted, ...p } = focusResult;
    s.predictions = { focus: { ...p, label: predicted, ...(i ? {
      review_view: "compact", focus_reason: "context", interior_box: null, pre_guard: predicted, guard_action: "unchanged",
      retry_probability: 0.2, marginal_gain: 0.01, marginal_seconds: 0.5,
      question_candidate: i === 1 ? "error_risk" : "none", question_gain: -0.01, question_seconds: 2.5,
    } : {}) } };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=focus]");
  const summary = await page.innerText("[data-route=focus]");
  assert.match(summary, /창 내부 분석 1건/);
  assert.match(summary, /확대 재검토 0건/);
  assert.match(summary, /원본 축소 3건/);
  for (const id of ["guardChanged", "interior", "pricedSkip"]) {
    await page.click("[data-filter=" + id + "]");
    const found = page.locator("#samples button:visible");
    assert.equal(await found.count(), 1);
    await found.first().click();
    await page.waitForSelector("[data-strategy=focus]");
    const txt = await page.innerText("[data-strategy=focus]");
    if (id === "pricedSkip") {
      assert.match(txt, /추가 질문 확률 20.0%/);
      assert.match(txt, /추가분 \+1.00%p · 0.50초/);
      assert.match(txt, /-1.00%p · 2.50초/);
    } else {
      assert.match(txt, /창 내부의 행동을 반영/);
      assert.equal(await page.innerText("[data-layer=modal]"), "창 내부");
    }
    await page.keyboard.press("Escape");
  }
});

test("origin compares both policies and separates ownership, vetoes and optional probes", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 880 } });
  page.setDefaultTimeout(3500);
  const report = fixture("origin");
  const setup = { threshold: 0.998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 } };
  report.models = [
    { ...report.models[0], ...setup, id: "focus", name: "창 내부·변경 근거", interior_count: 1 },
    { ...report.models[1], ...setup, id: "origin", name: "요소 소속·첫 답 보호", interior_count: 1,
      owner_scored: 2, ownership_changes: 1, protected_first: 1, protection_wins: 1, protection_losses: 0 },
  ];
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...o } = originResult;
  const { predicted: inner, ...inside } = focusResult;
  const regular = { ...o, label: predicted, owner_action: "none", owner_score: null,
    protect_score: null, protect_veto: false, before_protect: "기타", probe_bucket: "page" };
  report.samples.forEach((s, i) => {
    const focus = i === 2 ? { ...inside, label: inner } : { ...regular, question_candidate: i === 0 ? "error_risk" : "none" };
    const origin = [{ ...o, label: predicted }, { ...regular, owner_score: 0, question_candidate: "role_conflict",
      question_seconds: 2.5, question_gain: 0.01, probe_bucket: "missing_results" }, regular, { ...inside, label: inner }][i];
    s.predictions = { focus, origin };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=origin]");
  const summary = await page.innerText("[data-route=origin]");
  assert.match(summary, /첫 답 보호 1건/);
  assert.match(summary, /소속 확인 2건/);
  for (const [id, count] of Object.entries({
    interior: 2, guardChanged: 2, pricedSkip: 2,
    ownerScored: 2, ownerChanged: 1, protectCandidate: 1, protectVeto: 1,
  })) {
    await page.click("[data-filter=" + id + "]");
    const found = page.locator("#samples button:visible");
    assert.equal(await found.count(), count, id);
    if (id !== "protectVeto" && id !== "ownerScored") continue;
    await found.last().click();
    const detail = page.locator("[data-strategy=origin]");
    const txt = await detail.innerText();
    if (id === "protectVeto") {
      assert.match(txt, /첫 답 보호 · 4B 판정 유지/);
      assert.match(txt, /변경 후보\s+목록/);
      assert.match(txt, /첫 답이 맞을 확률 72.0%/);
    } else {
      assert.match(txt, /검색창 소속 확률 · 0.0%/);
      assert.match(txt, /결과 목록 누락 가능성/);
      assert.match(txt, /시간 대비 예상 개선 폭이 작아 생략/);
    }
    await page.keyboard.press("Escape");
  }
});

test("layers shows state corrections and the dedicated banner box", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale:"ko-KR", reducedMotion:"reduce", viewport:{width:390,height:880} });
  page.setDefaultTimeout(4000);
  const report = fixture("origin");
  report.models = ["origin","layers"].map((id,i) => ({
    ...report.models[i], id, name:i ? "활성 상태·배너 탐지" : "요소 소속·첫 답 보호",
    threshold:.998, reviewed:4, params:{window_max_reviews:3, window_target_ms:8000},
    state_changes:1, banner_added:1, banner_removed:0, banner_objects_used:1,
  }));
  report.available_models=report.models.map(({id,name})=>({id,name,ready:true}));
  const {predicted,...base}=originResult;
  report.samples.forEach((s,i)=>{
    const origin={...base,label:predicted};
    const layers={...origin,state_choice:"inline",state_before_label:"기타",state_before_search:"active",
      state_search:.09,state_modal:.01,state_inline:.86,state_other:.04,
      state_before_banner:false,state_changed:i===0,strip_selected:i===0,strip_score:.89,strip_ms:4.8,
      strip_box:[0,.01,1,.06],search_state:i?"active":"inline",is_banner:i===0};
    s.predictions={origin,layers};
  });
  await openLayerReport(page,report);
  await page.waitForSelector("[data-route=layers]");
  for (const id of ["stateChanged","stripSelected","stripAdded","searchReleased"]) {
    await page.click("[data-filter="+id+"]");
    assert.equal(await page.locator("#samples button:visible").count(),1);
  }
  await page.locator("#samples button:visible").first().click();
  const txt=await page.innerText("[data-strategy=layers]");
  assert.match(txt,/일반 입력란 86.0%/);
  assert.match(txt,/배너 전용 탐지 · 채택/);
  if (await page.locator("[data-method=layers]").count()) await page.click("[data-method=layers]");
  await page.click("[data-layer=strip]");
  assert.equal(await page.locator("[data-layer=strip]").getAttribute("aria-pressed"),"true");
  const banner = page.locator('canvas[aria-label*="배너 후보 · 채택"]');
  await banner.waitFor({ state: "visible" });
  assert.equal(await banner.evaluate(el => el.getContext("2d").strokeStyle), "#00776d");
  assert.match(await page.locator(".layer-controls ~ small[role=status]").innerText(), /실선 · 점수 0.890/);
});

test("purpose exposes extra reviews and separates modal scoring from actual changes", async (t) => {
  const browser = await chromium.launch({args:["--disable-gpu"]});
  t.after(() => browser.close());
  const page = await browser.newPage({locale:"ko-KR", reducedMotion:"reduce", viewport:{width:390,height:880}});
  page.setDefaultTimeout(4000);
  const report = fixture("purpose");
  report.models = ["layers","purpose"].map((id,i) => ({
    ...report.models[i], id, name:i ? "활성 점수·모달 작업" : "활성 상태·배너 탐지",
    threshold:.998, reviewed:4, params:{window_max_reviews:3,window_target_ms:8000},
    state_promotions:1, action_evaluated:2, action_changes:1,
  }));
  report.available_models = report.models.map(({id,name})=>({id,name,ready:true}));
  const {predicted,...base}=originResult;
  report.samples.forEach((s,i)=>{
    const layers={...base,label:predicted, state_choice:"modal",state_before_label:"기타",state_changed:i===1};
    const purpose={...layers,state_changed:i===0,route_search:.03,route_modal:.72,state_promoted:i===0,
      action_score:i<2 ? .85 : null,action_applied:i===0,before_action:"기타"};
    s.predictions={layers,purpose};
  });
  await openLayerReport(page,report);
  await page.waitForSelector("[data-route=purpose]");
  for(const [id,count] of [["stateChanged",2],["statePromoted",1],["actionScored",2],["actionChanged",1]]){
    await page.click("[data-filter="+id+"]");
    assert.equal(await page.locator("#samples button:visible").count(),count);
  }
  await page.locator("#samples button:visible").first().click();
  const detail=await page.innerText("[data-strategy=purpose]");
  assert.match(detail,/재검토 전 활성 점수 · 8B 재검토 추가/);
  assert.match(detail,/설정 점수 0.850 · 설정으로 조정/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#purpose-hint"));
  await page.locator("input[value=purpose]").uncheck();
  assert.ok(await page.isHidden("#purpose-hint"));
});

test("structure keeps the method union and shows contours apart from cropped inputs", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 880 } });
  page.setDefaultTimeout(4000);
  const report = fixture("structure");
  report.models = ["purpose", "structure"].map((id, i) => ({
    ...report.models[i], id, name: i ? "모달 경계·반복 구조" : "활성 점수·모달 작업",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    panel_recovered: 1, structure_promotions: 1, verdict_changes: 1,
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((s, i) => {
    const purpose = { ...base, label: predicted, state_choice: "modal", state_before_label: "기타",
      state_changed: i === 0, route_search: .02, route_modal: .45, state_promoted: i === 3,
      action_score: i === 1 ? .88 : null, action_applied: i === 1, before_action: "기타",
      search_state: "unknown", review_view: "compact", focus_reason: "context", modal_box: null,
      region_box: null, field_box: null, result_box: null, pre_box: null };
    const structure = { ...purpose, label: i === 0 ? "설정" : predicted,
      state_changed: i === 1, state_promoted: i === 2, action_score: i < 3 ? .7 : null,
      action_applied: i === 2, panel_box: i === 0 ? [.25,.1,.5,.4] : null, panel_score: .91,
      structure_promoted: i === 0, structure_reason: i === 0 ? "panel" : "none",
      repeat_score: .238, structure_ms: 18, prior_verdict: predicted,
      final_candidate: "설정", final_changed: i === 0, final_score: .9 };
    s.predictions = { purpose, structure };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=structure]");
  for (const [id, n] of [["stateChanged", 2], ["statePromoted", 2], ["actionScored", 3],
    ["actionChanged", 2], ["structurePromoted", 1], ["panelRecovered", 1], ["finalChanged", 1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=structure]");
  assert.match(detail, /모달 경계 단서로 8B 재검토 추가/);
  assert.match(detail, /반복 구조 점수 0.238/);
  assert.match(detail, /최종 후보 · 설정 · 점수 0.900/);
  assert.match(detail, /최종 판정 전/);
  assert.doesNotMatch(detail, /모달의 위치를 찾지 못했습니다|기존 재검토 유지/);
  const canvas = page.locator('canvas[aria-label*="모달 경계 후보"]');
  await canvas.waitFor({ state: "visible" });
  assert.equal(await canvas.evaluate((el) => el.width), 800);
  assert.ok(await page.isHidden("[data-layer=modal]"));
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#structure-hint"));
  await page.locator("input[value=structure]").uncheck();
  assert.ok(await page.isHidden("#structure-hint"));
});

test("joint shows state, banner and vote changes independently and shares the structure filters", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 880 } });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("joint");
  report.models = ["structure", "joint"].map((id, i) => ({
    ...report.models[i], id, name: i ? "상태 재판정·근거 통합" : "모달 경계·반복 구조",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    structure_promotions: 1, joint_state_changes: 2, relation_changes: 1, vote_changes: 1,
    joint_fixes: 1, joint_losses: 0,
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((s, i) => {
    const structure = { ...base, label: predicted, state_choice: "inline", state_before_label: "기타",
      search_state: "inline", is_banner: i === 0, modal_active: false, review_view: "compact",
      focus_reason: "context", modal_box: null, region_box: null, field_box: null, result_box: null,
      pre_box: null, repeat_score: .13, structure_ms: 12, prior_verdict: predicted,
      panel_box: i === 2 ? [.2,.2,.6,.45] : null, panel_score: .91,
      structure_promoted: i === 2, structure_reason: i === 2 ? "panel" : "none" };
    const joint = { ...structure, initial_state: "inline", state_choice: i < 2 ? "modal" : "inline",
      initial_banner: i === 0, is_banner: false, modal_active: i < 2, before_joint: predicted,
      search_state: i < 2 ? "unknown" : "inline", joint_search: .01, joint_modal: .92, joint_banner: .04,
      panel_box: i === 0 ? [.2,.2,.6,.45] : null, structure_promoted: i === 0, structure_reason: i === 0 ? "panel" : "none",
      joint_state_changed: i < 2, relation_changed: i === 0, before_vote: "랜딩",
      vote_candidate: i < 2 ? "설정" : null, vote_score: i === 0 ? .912 : i === 1 ? .51 : null,
      vote_changed: i === 0, label: i === 0 ? "설정" : "랜딩" };
    s.predictions = { structure, joint };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=joint]");
  assert.match(await page.innerText("[data-route=joint]"), /근거 통합 후보 평가\s*2건/);
  assert.match(await page.innerText("[data-route=joint]"), /재판정·통합으로 바로잡은 답\s*1건/);
  for (const [id, n] of [["structurePromoted", 2], ["panelRecovered", 2], ["jointStateChanged", 2],
    ["relationChanged", 1], ["voteScored", 2], ["voteChanged", 1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=joint]");
  assert.match(detail, /일반 입력란 → 차단 창/);
  assert.match(detail, /배너 있음 → 없음/);
  assert.match(detail, /근거 통합 · 후보 설정 · 점수 0.912/);
  assert.match(detail, /재판정 전/);
  assert.match(detail, /근거 통합 전/);
  await page.locator('canvas[aria-label*="모달 경계 후보"]').waitFor({ state: "visible" });
  await page.keyboard.press("Escape");
  await page.click("[data-filter=voteScored]");
  await page.locator("#samples button:visible").nth(1).click();
  const retained = await page.innerText("[data-strategy=joint]");
  assert.match(retained, /후보 설정 · 점수 0.510\s*직전 판정 유지/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#joint-hint"));
  await page.locator("input[value=joint]").uncheck();
  assert.ok(await page.isHidden("#joint-hint"));
  assert.deepEqual(errors, []);
});

test("transition separates gate adoption from visible search changes and keeps each prior state", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 880 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("transition");
  report.models = ["joint", "transition"].map((id, i) => ({
    ...report.models[i], id, name: i ? "판정 유지·화면 변화" : "상태 재판정·근거 통합",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 2, transition_ms: 15, gate_scored: 2, gate_overrides: 1, opened_by_change: 1,
    transition_fixes: 1, transition_losses: 0,
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((s, i) => {
    const joint = { ...base, label: predicted, initial_state: "inline", state_choice: "inline",
      search_state: "inline", modal_active: false, initial_banner: false, is_banner: true,
      joint_state_changed: false, relation_changed: true, before_joint: predicted, before_vote: predicted,
      vote_score: i === 3 ? .89 : null, vote_candidate: i === 3 ? "목록" : null,
      joint_search: .15, joint_modal: .02, joint_banner: .32, vote_changed: false };
    const transition = { ...joint, prior_surface: { state_choice: "inline", is_banner: true },
      before_transition: predicted, gate_candidate: i < 2 ? "page" : "banner",
      gate_override: i === 0, gate_score: i < 2 ? (i === 0 ? .72 : .31) : null,
      surface_after_gate: i === 0 ? "page" : "banner", change_ms: 7.5,
      vote_score: i === 1 ? .69 : null, vote_candidate: i === 1 ? "상세" : null,
      opened_by_change: i === 0, transition_state_changed: i === 0, transition_banner_changed: i === 0,
      is_banner: i !== 0, state_choice: i === 0 ? "search" : "inline",
      search_state: i === 0 ? "active" : "inline", modal_active: i === 0,
      change_status: ["paired", "paired", "mismatch", "missing"][i],
      change_ratio: i < 2 ? .285 : null, open_score: i < 2 ? .94 : null };
    s.predictions = { joint, transition };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=transition]");
  const summary = await page.innerText("[data-route=transition]");
  assert.match(summary, /상태 유지 판단\s*2건/);
  assert.match(summary, /조작 전후 비교\s*2건/);
  assert.match(summary, /화면 변화로 검색창 확인\s*1건/);
  assert.match(summary, /근거 통합 후보 평가\s*1건/);
  for (const [id, n] of [["voteScored", 2], ["gateScored", 2], ["gateOverride", 1],
    ["transitionState", 1], ["transitionBanner", 1], ["pairedFrames", 2], ["openedByChange", 1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=transition]");
  assert.match(detail, /활성 상태 재판정 · 일반 입력란 → 일반 입력란/);
  assert.match(detail, /변경 점수 0.720 · 후보 채택/);
  assert.match(detail, /변화 영역 28.5% · 검색창 열림 점수 0.940/);
  assert.match(detail, /최종 상태 · 열린 검색창/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=all]");
  for (const [i, expected] of [[1, /변경 점수 0.310 · 직전 상태 유지/],
    [2, /두 화면의 크기가 달라 비교 생략/], [3, /이전 화면 없이 현재 화면만 사용/]]) {
    await page.locator("#samples button:visible").nth(i).click();
    assert.match(await page.innerText("[data-strategy=transition]"), expected);
    await page.keyboard.press("Escape");
  }
  await page.click("#repeat");
  assert.ok(await page.isVisible("#transition-hint"));
  await page.locator("input[value=transition]").uncheck();
  assert.ok(await page.isHidden("#transition-hint"));
  assert.deepEqual(errors, []);
});

test("transition library form pairs compatible images and invalidates a stale suggestion", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4500);
  const errors = [], requests = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const item = { id: 1, revision: 3, title: "조작 후", tags: [], boards: [], width: 800, height: 600,
    category: "목록", platform: "웹", theme: "라이트", colors: [], similar: [], report: { suggestions: [] } };
  const items = [item, { ...item, id: 2, title: "조작 전" }, { ...item, id: 3, width: 700, title: "크기 다름" }];
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    assert.equal(u.origin, origin);
    if (u.pathname === "/api/library")
      return route.fulfill({ json: { items, categories: ["목록"], boards: [], colors: [], cascadeReady: true } });
    if (u.pathname === "/api/screens/1") return route.fulfill({ json: item });
    if (u.pathname.startsWith("/media/")) return route.fulfill({ path: path.join(web, "logo.svg") });
    if (u.pathname === "/api/screens/1/classify") {
      const payload = route.request().postDataJSON();
      requests.push(payload);
      return route.fulfill({ json: { ...originResult, initial_state: "other", state_choice: "search",
        prior_surface: { state_choice: "other", is_banner: false }, gate_candidate: "page", surface_after_gate: "page",
        gate_override: false, change_status: payload.before_id ? "paired" : "missing", open_score: .92,
        change_ratio: .27, opened_by_change: !!payload.before_id, wall_ms: 7110,
        ...(payload.results && { result_kind:"popular", list_error_score:.91, before_list:"목록", list_changed:true,
          kind_scores:{results:.1,popular:.75,none:.05,empty:.1} }),
        ...((payload.results || payload.stable) && { rivalry_score:.74, rivalry_applied:true, task_keep_score:.85,
          task_before_guard:"기타", task_protected:true, ocr_attempts:2, ocr_recovered:true }),
        ...((payload.results || payload.stable || payload.veto) && { result_score: .87, excluded: ["banner", "modal"],
          exclusion_scores: { search: .12, modal: .9, banner: .8, page: .99 } }),
        ...((payload.results || payload.stable || payload.veto || payload.contest) && { input_box: [.2,.1,.3,.1], field_change: .054, field_stay: .91, close_guard: false,
          gate_candidate: "search", candidate_scores: { page: .12, banner: .05, search: .8, modal: .03 } }),
        ...((payload.results || payload.stable || payload.veto || payload.contest || payload.locality) && { motion_kind: "stay", scene_kind: "control", scene_stay: .11,
          local_stay: .95, motion_stay: .79, vicinity_box: [.1,.1,.5,.2], vicinity_change: .01, outside_change: .37 }) } });
    }
    return route.fulfill({ path: path.join(web, u.pathname === "/" ? "index.html" : u.pathname) });
  });
  await page.goto(origin + "/");
  await page.click('button.preview[data-do="view:1"]');
  await page.check("#use-transition");
  assert.equal(await page.locator("#before-screen option").count(), 2);
  await page.click("#before-screen-button");
  await page.locator("#before-screen-options [role=option]").nth(1).click();
  assert.equal(await page.getAttribute("#before-frame img", "src"), "/media/2/thumb");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result .review-evidence");
  assert.match(await page.innerText("#routing-result"), /화면 변화로 열린 검색창 확인/);
  await page.click("#before-screen-button");
  await page.locator("#before-screen-options [role=option]").first().click();
  assert.equal(await page.locator("#routing-result .review-evidence").count(), 0);
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result .review-evidence");
  assert.match(await page.innerText("#routing-result"), /이전 화면 없이 현재 화면만 사용/);
  await page.check("#use-locality");
  await page.click("#before-screen-button");
  await page.locator("#before-screen-options [role=option]").nth(1).click();
  await page.click("[data-do=classify]");
  await page.waitForSelector("#routing-result .review-evidence");
  assert.match(await page.innerText("#routing-result"), /영역 안 1.0% · 영역 밖 37.0%/);
  assert.match(await page.innerText("#routing-result"), /전체 0.110 · 영역 0.950 · 결합 0.790/);
  assert.ok(await page.isVisible("#learned-vicinity"));
  await page.check("#use-contest");
  assert.equal(await page.locator("#before-screen").inputValue(), "2");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#learned-input");
  assert.match(await page.innerText("#routing-result"), /내부 변화 5.4% · 유지 점수 0.910/);
  assert.match(await page.innerText("#routing-result"), /검색창 0.800 · 본문 0.120 · 일반 배너 0.050 · 다른 창 0.030/);
  await page.click('[aria-controls="learned-input"]');
  assert.ok(await page.isHidden("#learned-input"));
  await page.check("#use-veto");
  assert.equal(await page.locator("#before-screen").inputValue(), "2");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#learned-input");
  const evidence = await page.innerText("#routing-result");
  assert.match(evidence, /검색 결과 목록 점수 · 0.870/);
  assert.match(evidence, /다른 창 0.900 \(제외\) · 일반 배너 0.800 \(제외\) · 본문 0.990/);
  assert.match(evidence, /실제 제외 · 다른 창, 일반 배너/);
  assert.doesNotMatch(evidence, /본문 0.990 \(제외\)/);
  await page.check("#use-stable");
  assert.equal(await page.locator("#before-screen").inputValue(), "2");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#learned-input");
  const stable = await page.innerText("#routing-result");
  assert.match(stable, /검색창 점수 0.740 · 반영/);
  assert.match(stable, /기존 유형 유지 점수 0.850 · 기존 유형 보호/);
  assert.match(stable, /OCR · 2회 시도 · 재시도 성공/);
  await page.check("#use-results");
  assert.equal(await page.locator("#before-screen").inputValue(), "2");
  await page.click("[data-do=classify]");
  await page.waitForSelector("#learned-input");
  const results = await page.innerText("#routing-result");
  assert.match(results, /검색창 내용 · 인기·추천 검색어/);
  assert.match(results, /4B 목록 판정 오류 가능성 · 0.910/);
  assert.match(results, /교정 전 목록 → 최종 기타 · 목록 판정 교정/);
  assert.match(results, /OCR · 2회 시도 · 재시도 성공/);
  await page.check("#use-joint");
  assert.ok(await page.isHidden("#before-frame"));
  assert.deepEqual(requests, [
    { revision: 3, transition: true, before_id: "2" },
    { revision: 3, transition: true },
    { revision: 3, locality: true, before_id: "2" },
    { revision: 3, contest: true, before_id: "2" },
    { revision: 3, veto: true, before_id: "2" },
    { revision: 3, stable: true, before_id: "2" },
    { revision: 3, results: true, before_id: "2" },
  ]);
  assert.deepEqual(errors, []);
});

test("motion distinguishes deferred changes, scores and prior transition decisions", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 880 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("motion");
  report.models = ["transition", "motion"].map((id, i) => ({
    ...report.models[i], id, name: i ? "변화 기반 판정 유지" : "판정 유지·화면 변화",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 3, gate_scored: 2, gate_overrides: 1, motion_deferred: 1,
    motion_open_count: 1, motion_banner_count: 1, motion_close_count: 1, motion_unknown_count: 1,
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    const transition = { ...base, label: predicted, initial_state: "search", state_choice: "search",
      prior_surface: { state_choice: "search", is_banner: false }, before_transition: predicted,
      gate_candidate: "page", gate_score: i === 3 ? .8 : null, gate_override: i === 3,
      surface_after_gate: i === 3 ? "page" : "search",
      change_status: i === 3 ? "missing" : "paired", open_score: i < 3 ? .17 : null,
      change_ratio: i < 3 ? .152 : null, change_ms: 9, opened_by_change: false };
    const motion = { ...transition, gate_score: i < 2 ? [.32, .84][i] : null, gate_override: i === 1,
      surface_after_gate: i === 1 ? "banner" : "search", motion_kind: ["close","banner","open","unknown"][i],
      motion_open: i < 3 ? [.04,.04,.82][i] : null, motion_stay: i < 3 ? .08 : null,
      motion_close: i < 3 ? [.82,.04,.04][i] : null, motion_banner: i < 3 ? [.04,.82,.04][i] : null,
      motion_control: i < 3 ? .02 : null };
    sample.predictions = { transition, motion };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=motion]");
  assert.match(await page.innerText("[data-route=motion]"), /변경 보류\s*1건/);
  for (const [id, n] of [["gateScored",3],["gateOverride",2],["pairedFrames",3],["motionOpen",1],
    ["motionBanner",1],["motionClose",1],["motionDeferred",1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=motion]");
  assert.match(detail, /전후 변화 유형 · 검색창 닫힘/);
  assert.match(detail, /검색창 닫힘 0.820/);
  assert.match(detail, /변경 점수 0.320 · 변경 보류/);
  assert.match(detail, /기존 검색창 열림 점수 0.170/);
  assert.doesNotMatch(await page.innerText("[data-strategy=transition]"), /전후 변화 유형/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#motion-hint"));
  await page.locator("input[value=motion]").uncheck();
  assert.ok(await page.isHidden("#motion-hint"));
  assert.deepEqual(errors, []);
});

test("locality filters changes in search vicinity and isolates the previous strategy", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce" });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("locality");
  report.models = ["motion", "locality"].map((id, i) => ({
    ...report.models[i], id, name: i ? "검색 영역·화면 변화" : "변화 기반 판정 유지",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 4, vicinity_count: 2, scene_revisions: 1,
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    const motion = { ...base, label: predicted, initial_state: "search", state_choice: "search",
      prior_surface: { state_choice: "search", is_banner: false }, change_status: "paired",
      open_score: .12, change_ratio: .28, motion_kind: "control", motion_stay: .05 };
    const locality = { ...motion, motion_kind: i ? "control" : "stay", scene_kind: "control",
      motion_stay: i ? .05 : .91, scene_stay: .05, local_stay: i < 2 ? .98 : null,
      vicinity_box: i < 2 ? [.1,.2,.5,.3] : null, vicinity_change: i < 2 ? .025 : null,
      outside_change: i < 2 ? .31 : null };
    sample.predictions = { motion, locality };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=locality]");
  assert.match(await page.innerText("[data-route=locality]"), /검색 영역 확인\s*2건/);
  for (const [id, n] of [["vicinity",2],["sceneRevised",1],["motionStay",1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  assert.match(await page.innerText("[data-strategy=locality]"), /전체 0.050 · 영역 0.980 · 결합 0.910/);
  assert.doesNotMatch(await page.innerText("[data-strategy=motion]"), /검색 영역 안팎/);
  assert.ok(await page.isVisible("[data-layer=vicinity]"));
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#locality-hint"));
  assert.deepEqual(errors, []);
});

test("contest separates candidate rankings, input changes and search vicinity", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 900 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("contest");
  report.models = ["locality", "contest"].map((id, i) => ({
    ...report.models[i], id, name: i ? "다중 후보·입력란 변화" : "검색 영역·화면 변화",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 3, vicinity_count: 2, scene_revisions: 1,
    ...(i && { ranked_count: 3, input_count: 2, close_guard_count: 1 }),
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    const locality = { ...base, label: predicted, initial_state: "search", state_choice: "inline",
      prior_surface: { state_choice: "search", is_banner: false }, change_status: i < 3 ? "paired" : "missing",
      open_score: .12, change_ratio: .28, motion_kind: i ? "control" : "close", scene_kind: "control",
      scene_stay: .05, local_stay: .09, motion_stay: .06, vicinity_box: i < 2 ? [.1,.2,.5,.3] : null };
    const contest = { ...locality, input_box: i < 2 ? [.2,.3,.25,.1] : null, field_stay: i < 2 ? .11 : null,
      field_change: i < 2 ? .23 : null, gate_candidate: "page", gate_score: i ? null : 1, gate_override: !i,
      candidate_scores: i < 3 ? { search:.75, modal:.04, banner:.01, page:.2 } : null,
      close_guard: i === 0, surface_after_gate: "page" };
    sample.predictions = { locality, contest };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=contest]");
  assert.match(await page.innerText("[data-route=contest]"), /입력란 전후 비교\s*2건/);
  for (const [id, n] of [["ranked",3],["vicinity",2],["inputCompared",2],["closeGuard",1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=contest]");
  assert.match(detail, /검색창 0.750 · 본문 0.200 · 다른 창 0.040 · 일반 배너 0.010/);
  assert.match(detail, /선택 후보 · 본문 · 닫힘 감지로 검색창 제외/);
  assert.doesNotMatch(await page.innerText("[data-strategy=locality]"), /상태 후보 점수/);
  assert.ok(await page.isVisible("[data-layer=input]"));
  await page.click("[data-layer=vicinity]");
  await page.click("[data-layer=input]");
  assert.equal(await page.getAttribute("[data-layer=input]", "aria-pressed"), "true");
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#contest-hint"));
  assert.deepEqual(errors, []);
});

test("veto reports independent exclusion scores and filters by actual exclusions only", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 900 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("veto");
  report.models = ["contest", "veto"].map((id, i) => ({
    ...report.models[i], id, name: i ? "후보별 제외·검색 결과 구분" : "다중 후보·입력란 변화",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 3, ranked_count: 3, input_count: 2, close_guard_count: 1,
    ...(i && { result_score_mean: .46, exclusion_count: 2, excluded_search_count: 1,
      excluded_modal_count: 1, excluded_banner_count: 2, excluded_page_count: 1 }),
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    const contest = { ...base, label: predicted, prior_surface: { state_choice: "search", is_banner: false },
      initial_state: "search", state_choice: i ? "search" : "inline", change_status: i < 3 ? "paired" : "missing",
      motion_kind: i ? "stay" : "close", input_box: i < 2 ? [.2,.3,.25,.1] : null,
      field_change: i < 2 ? .17 : null, field_stay: i < 2 ? .1 : null, close_guard: i === 0,
      gate_candidate: i ? "search" : "page", gate_score: i ? null : 1, gate_override: !i,
      candidate_scores: i < 3 ? { search:.42, modal:.04, banner:.01, page:.53 } : null };
    const veto = { ...contest, result_score: [.09, .84, .45, null][i],
      excluded: [["search", "banner"], ["modal", "banner", "page"], [], []][i],
      exclusion_scores: i < 3 ? { search:.61, modal:.93, banner:.78, page:.97 } : null };
    sample.predictions = { contest, veto };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=veto]");
  const summary = await page.innerText("[data-route=veto]");
  assert.match(summary, /검색 결과 목록 평균 점수\s*0.460/);
  assert.match(summary, /후보를 제외한 화면\s*2건/);
  assert.match(summary, /일반 배너 제외\s*2건/);
  for (const [id, n] of [["ranked",3], ["anyExcluded",2], ["exclude_banner",2], ["exclude_modal",1],
    ["exclude_page",1], ["exclude_search",1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=veto]");
  assert.match(detail, /검색 결과 목록 점수 · 0.090/);
  assert.match(detail, /실제 제외 · 검색창, 일반 배너/);
  assert.match(detail, /검색창 0.610 \(제외\)/);
  assert.doesNotMatch(detail, /본문 0.970 \(제외\)/);
  assert.doesNotMatch(await page.innerText("[data-strategy=contest]"), /후보별 제외 점수/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=all]");
  await page.locator("#samples button:visible").nth(3).click();
  assert.doesNotMatch(await page.innerText("[data-strategy=veto]"), /검색 결과 목록 점수|후보별 제외 점수/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#veto-hint"));
  assert.deepEqual(errors, []);
});

test("stable shows competing search and banner evidence, task retention and OCR retries", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 900 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("stable");
  report.models = ["veto", "stable"].map((id, i) => ({
    ...report.models[i], id, name: i ? "검색·배너 경합과 유형 보호" : "후보별 제외·검색 결과 구분",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: 8000 },
    paired_frames: 3, ranked_count: 3, input_count: 2, close_guard_count: 1,
    ...(i && { rivalry_count: 2, rivalry_applied_count: 1, task_protected_count: 1,
      ocr_retry_count: 2, ocr_missing_count: 2, ocr_recovered_count: 1 }),
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    const veto = { ...base, label: predicted, prior_surface: { state_choice: "search", is_banner: false },
      initial_state: "search", state_choice: "search", change_status: i < 3 ? "paired" : "missing",
      motion_kind: i ? "stay" : "close", gate_candidate: "search", gate_score: null, gate_override: false,
      candidate_scores: i < 3 ? { search:.72, modal:.04, banner:.21, page:.03 } : null, excluded: [],
      result_score: i < 3 ? .74 : null, surface_after_gate: "search" };
    const stable = { ...veto, rivalry_score: [.8,0,null,null][i], rivalry_applied: !i,
      task_before_guard: i ? predicted : "기타", task_keep_score: i ? null : .92, task_protected: !i,
      ocr_attempts: [2,2,1,0][i], ocr_recovered: !i, banner_signal: i % 2 ? "unavailable" : "none",
      excluded: i ? [] : ["banner"] };
    sample.predictions = { veto, stable };
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=stable]");
  const summary = await page.innerText("[data-route=stable]");
  assert.match(summary, /검색창·배너 경합\s*2건/);
  assert.match(summary, /재시도 성공\s*1건/);
  for (const [id, n] of [["rivalry",2], ["rivalryApplied",1], ["taskProtected",1], ["ocrRetry",2],
    ["ocrMissing",2], ["exclude_banner",1], ["ocrRecovered",1]]) {
    await page.click("[data-filter=" + id + "]");
    assert.equal(await page.locator("#samples button:visible").count(), n, id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=stable]");
  assert.match(detail, /검색창 점수 0.800 · 반영/);
  assert.match(detail, /보호 전 기타 → 최종/);
  assert.match(detail, /OCR · 2회 시도 · 재시도 성공/);
  assert.match(detail, /실제 제외 · 일반 배너/);
  assert.doesNotMatch(await page.innerText("[data-strategy=veto]"), /대표 유형 보호/);
  await page.keyboard.press("Escape");
  await page.click("[data-filter=ocrMissing]");
  await page.locator("#samples button:visible").first().click();
  assert.match(await page.innerText("[data-strategy=stable]"), /OCR · 2회 시도 · 판독 불가/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#stable-hint"));
  assert.deepEqual(errors, []);
});

test("results separates search content and counts list corrections against the previous stage", async (t) => {
  const browser = await chromium.launch({ args: ["--disable-gpu"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "ko-KR", reducedMotion: "reduce", viewport: { width: 390, height: 900 } });
  page.setDefaultTimeout(4500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const report = fixture("results");
  report.models = ["stable", "results"].map((id, i) => ({
    ...report.models[i], id, name: i ? "검색 결과 구분·목록 교정" : "검색·배너 경합과 유형 보호",
    threshold: .998, reviewed: 4, params: { window_max_reviews: 3, window_target_ms: i ? 5000 : 8000 },
    paired_frames: 3, ranked_count: 3, input_count: 2, close_guard_count: 1,
    ...(i && { result_results_count:1, result_popular_count:1, result_none_count:1, result_empty_count:0,
      result_inactive_count:1, list_changed_count:2, list_fixed_count:1, list_lost_count:1 }),
  }));
  report.available_models = report.models.map(({ id, name }) => ({ id, name, ready: true }));
  const { predicted, ...base } = originResult;
  report.samples.forEach((sample, i) => {
    sample.label="목록";
    const stable = { ...base, label: predicted, prior_surface: { state_choice:"search", is_banner:false },
      initial_state:"search", state_choice:"search", change_status:i<3?"paired":"missing", motion_kind:"stay",
      gate_candidate:"search", gate_score:null, gate_override:false, excluded:[], rivalry_score:i===3 ? .5 : null,
      task_before_guard:predicted, task_keep_score:null, task_protected:false, ocr_attempts:1, ocr_recovered:false };
    const results = { ...stable, label:i?"기타":"목록", result_kind:["results","popular","none","inactive"][i],
      kind_scores:i<3?{results:.7,popular:.2,none:.1,empty:0}:null, list_error_score:i<3 ? .8 : null,
      before_list:i===1?"목록":"기타", list_changed:i<2, rivalry_score:i===0 ? .5 : null };
    sample.predictions={stable,results};
  });
  await openLayerReport(page, report);
  await page.waitForSelector("[data-route=results]");
  const summary = await page.innerText("[data-route=results]");
  assert.match(summary,/실제 검색 결과\s*1건/);
  assert.match(summary,/목록 판정 교정\s*2건/);
  for (const [id,n] of [["rivalry",2],["listChanged",2],["listLost",1],["result_popular",1],
    ["result_none",1],["result_inactive",1],["result_results",1],["listFixed",1]]) {
    await page.click("[data-filter="+id+"]");
    assert.equal(await page.locator("#samples button:visible").count(),n,id);
  }
  await page.locator("#samples button:visible").first().click();
  const detail = await page.innerText("[data-strategy=results]");
  assert.match(detail,/실제 검색 결과 0.700 · 인기·추천 검색어 0.200 · 검색 결과 없음 0.100 · 빈 검색창·안내 0.000/);
  assert.match(detail,/보호 전 기타 → 보호 직후 기타/);
  assert.match(detail,/교정 전 기타 → 최종 목록 · 목록 판정 교정/);
  assert.doesNotMatch(await page.innerText("[data-strategy=stable]"),/4B 목록 판정 오류 가능성/);
  await page.keyboard.press("Escape");
  await page.click("#criteria");
  assert.match(await page.innerText("#info-body"), /대기 목표는 5초/);
  await page.keyboard.press("Escape");
  await page.click("#repeat");
  assert.ok(await page.isVisible("#results-hint"));
  assert.deepEqual(errors, []);
});
