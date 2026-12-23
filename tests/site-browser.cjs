// Static web files and in-memory API only. No Framepick server, network or workspace DB.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs/promises");
const web = path.join(__dirname, "../web");
const origin = "http://127.0.0.1:4699";
const sample = {
  id: 1,
  width: 1280,
  height: 800,
  category: "목록",
  title: "여행 계획",
  platform: "웹",
  tags: [],
  colors: [],
  boards: [],
  similar: [],
  verified: 0,
  theme: "라이트",
  notes: "",
  report: { evidence: [], suggestions: [], regions: [] },
};
const result = {
  title: "여행 계획 · 가이드",
  status: 200,
  finalUrl: "https://example.org/plan?lang=ko#now",
  dom: {
    lang: "ko",
    headings: 13,
    h1: 1,
    links: 35,
    buttons: 12,
    inputs: 1,
    images: 24,
    missingAlt: 3,
    overflow: 12,
  },
  keyboard: {
    checked: 2,
    unmarked: 1,
    steps: [
      { name: "검색", role: "button", visible: true },
      { name: "도시 선택", role: "link", visible: false },
    ],
  },
  console: { errors: 0, failed: 1, blocked: 2 },
  issues: [
    {
      source: "DOM",
      level: "warning",
      title: "이미지 대체 텍스트 누락",
      detail: "alt 속성이 없는 이미지가 3개 있습니다.",
      fix: "이미지의 용도를 설명하는 대체 텍스트를 추가하세요.",
      selector: "section#itinerary img.cover",
      count: 3,
    },
    {
      source: "Playwright",
      level: "info",
      title: "키보드 초점 표시 확인",
      detail: "탭으로 이동한 요소에 윤곽선이나 그림자가 없습니다.",
      fix: "탭으로 직접 이동해 초점을 확인하세요.",
      selector: "",
      count: 1,
    },
    {
      source: "Lighthouse",
      level: "warning",
      title: "글자 명도 대비",
      detail: "color-contrast",
      fix: "배경색과 글자색을 확인하세요.",
      selector: "button.secondary",
      count: 2,
    },
  ],
  lighthouse: {
    performance: 82,
    accessibility: 92,
    seo: 98,
    lcp: 2542,
    fcp: 1005,
    cls: 0.0214,
    tbt: 292,
    version: "12.8.2",
  },
  timings: {
    browser: 1208,
    dom: 45,
    keyboard: 377,
    lighthouse: 7543,
    ai: 1355,
  },
  category: "목록",
  warning: "",
  assertion: { text: "여행 계획", passed: true },
};
const complete = {
  id: 1,
  url: "https://example.org/plan",
  device: "desktop",
  full: true,
  created: "2026-05-31T08:30:00Z",
  status: "done",
  stage: "완료",
  elapsed_ms: 10528,
  result,
  title: result.title,
};

(async () => {
  const browser = await chromium.launch();
  try {
    const p = await browser.newPage({
      locale: "ko-KR",
      viewport: { width: 1320, height: 940 },
      reducedMotion: "reduce",
      serviceWorkers: "block",
    });
    p.setDefaultTimeout(4700);
    const errors = [],
      requests = [],
      references = [];
    let runs = [],
      ready = true,
      aiReady = true,
      learningReady = false,
      multiReady = false,
      siglipReady = false,
      semanticReady = false,
      focusReady = false,
      regionsReady = false,
      intentReady = false,
      objectsReady = false,
      interactionsReady = false,
      reviewQueue = [],
      lastId = 0,
      imported = false;
    const training = {
      ready: true,
      labels: [
        "홈",
        "목록",
        "상세",
        "인증",
        "설정",
        "편집",
        "도구",
        "검색",
        "대시보드",
        "기타",
      ],
      revision: 0,
      active: 0,
      dirty: false,
      busy: false,
      changes: [],
      validationReady: true,
      experiments: [],
    };
    let trainingError = false,
      rejectMode = "local";
    function trainingState() {
      training.active = training.changes.filter((c) => c.applied).length;
      training.dirty = training.changes.some((c) => !c.applied);
      for (const r of runs) {
        const row = training.changes.find((c) => c.id === r.id);
        r.correction = row
          ? { category: row.category, applied: row.applied }
          : null;
      }
      return training;
    }
    const saveShot = async (label) => {
      if (!process.env.FRAMEPICK_TEST_SHOTS) return;
      await p.screenshot({
        path: path.join(
          process.env.FRAMEPICK_TEST_SHOTS,
          "site-" + label + ".png",
        ),
        fullPage: true,
      });
    };
    p.on("pageerror", (e) => {
      errors.push(e.message);
      console.error(e.message);
    });
    p.on("dialog", (d) => {
      errors.push(d.message());
      return d.dismiss();
    });
    await p.route("**/*", async (route) => {
      const req = route.request(),
        url = new URL(req.url()),
        u = url.pathname;
      assert.equal(url.origin, origin);
      const reply = (json) => route.fulfill({ json });
      const img = () => route.fulfill({ path: path.join(web, "logo.svg") });
      if (req.method() === "POST") {
        assert.equal(req.headers()["x-framepick"], "local");
        requests.push([u, req.postDataJSON()]);
      }
      if (u === "/api/library")
        return reply({
          items: imported ? [sample] : [],
          categories: ["목록"],
          boards: [],
          colors: [],
          feedback: [],
        });
      if (u === "/api/screens/1") return reply(sample);
      if (u.startsWith("/media/")) return img();
      if (u === "/api/ai/screens/1" && req.method() === "GET")
        return reply({
          engine: {
            ready: false,
            model: "Qwen",
            message: "설치가 필요합니다.",
          },
          jobs: [],
          current_job_ids: [],
        });
      if (u === "/api/sites") {
        if (req.method() === "GET")
          return reply({
            ready,
            aiReady,
            learningReady,
            multiReady,
            multiCount: 347,
            siglipReady,
            siglipCount: 1234,
            semanticReady,
            semanticCount: 1346,
            focusReady,
            focusCount: 2345,
            regionsReady,
            regionsCount: 3456,
            intentReady,
            intentCount: 4567,
            objectsReady,
            objectsCount: 5678,
            interactionsReady,
            interactionsCount: 4621,
            reviewQueue: reviewQueue.filter(
              ({ id }) =>
                !training.changes.some((row) => row.id === id) &&
                !runs.find((r) => r.id === id)?.confirmed,
            ),
            message: "브라우저를 설치하세요.",
            runs: runs.map(({ result, confirmed, ...summary }) => summary),
          });
        const run = {
          ...complete,
          id: ++lastId,
          ...req.postDataJSON(),
          status: "queued",
          stage: "대기 중",
          result: null,
        };
        runs.unshift(run);
        return reply(run);
      }
      if (/^\/api\/sites\/reference\/[0-9a-f]{16}$/.test(u)) {
        references.push(u);
        if (u.endsWith("ffffffffffffffff"))
          return route.fulfill({ status: 404 });
        return img();
      }
      if (u === "/api/sites/training/state") return reply(trainingState());
      if (
        u === "/api/sites/training/fit" ||
        u === "/api/sites/training/reset"
      ) {
        assert.deepEqual(req.postDataJSON(), { revision: training.revision });
        if (trainingError)
          return route.fulfill({
            status: 409,
            json: { detail: "다른 곳에서 수정했습니다." },
          });
        await new Promise((resolve) => setTimeout(resolve, 160));
        if (u.endsWith("fit")) {
          assert.equal(training.validationReady, true);
          const trial = {
            count: training.changes.length,
            runId: String(training.experiments.length + 1).padStart(32, "a"),
            created: new Date().toISOString(),
            revision: training.revision,
            baseline: "base".repeat(16),
            candidate: "test".repeat(16),
            size: 17,
            before: 12,
            after: rejectMode === "auto" ? 11 : 13,
            localBefore: 11,
            localAfter: rejectMode === "local" ? 10 : 11,
            fitMs: 362,
            validationMs: 1431,
            decision: rejectMode ? "rejected" : "accepted",
            reason: rejectMode
              ? "검증 결과가 낮아졌습니다."
              : "두 기준을 충족했습니다.",
          };
          // Retain a historical run without Optuna fields alongside new experiments.
          if (rejectMode !== "auto")
            trial.tuning = {
              trials: 40,
              bestTrial: rejectMode ? 0 : 17,
              seed: 42,
              size: 23,
              ms: 2751,
              score: 0.7462,
              accuracy: 0.82,
              balancedAccuracy: 0.713,
              localAccuracy: 0.77,
              localBalancedAccuracy: 0.69,
              params: {
                balance: 0.7,
                decay: 0.44,
                correction_weight: 2.151,
                regularization: 1.25,
              },
              classes: training.labels.map((label, i) => ({
                label,
                base: 10 + i,
                corrections: training.changes.filter(
                  (c) => c.category === label,
                ).length,
                classWeight: 1.07632,
                feedbackWeight: 1.7567,
              })),
            };
          if (!rejectMode) {
            Object.assign(trial.tuning, {
              size: 25,
              accuracy: 0.8,
              localAccuracy: 0.72,
              score: 0.7352,
              folds: [1, 2, 3, 4, 5].map((number) => ({
                number,
                trainSize: 20,
                size: 5,
                hits: 4,
                localHits: number > 3 ? 3 : 4,
                calls: number - 1,
              })),
            });
            trial.tuning.params.fusion_strength = 0.26;
            trial.tuning.classes[0].base += 25;
          }
          training.experiments.unshift(trial);
          if (rejectMode) return reply(trainingState());
        }
        training.revision++;
        training.changes.forEach((c) => (c.applied = u.endsWith("fit")));
        return reply(trainingState());
      }
      if (u.startsWith("/api/sites/")) {
        const [, , , _id, action] = u.split("/");
        const item = runs.find((r) => r.id === +_id);
        assert.ok(item, u);
        if (!action) return reply(item);
        if (action === "image") return img();
        if (action === "review") {
          const { confirmed } = req.postDataJSON();
          assert.equal(req.method(), "POST");
          assert.equal(typeof confirmed, "boolean");
          assert.equal(item.result.learning.regions.review, true);
          assert(!item.correction);
          item.confirmed = confirmed;
          return reply({ id: item.id, confirmed });
        }
        if (action === "correction") {
          if (item.regions) item.confirmed = false;
          const { category, revision, replaceId } = req.postDataJSON();
          assert.equal(revision, training.revision);
          if (item.duplicateCorrection) {
            assert.equal(replaceId, item.duplicateCorrection.id);
            training.changes = training.changes.filter(
              (c) => c.id !== replaceId,
            );
            if (item.duplicateCorrection.applied)
              training.changes.forEach((c) => (c.applied = false));
            item.duplicateCorrection = null;
          }
          assert.ok(category === null || training.labels.includes(category));
          assert.notEqual(category, item.result.category);
          if (item.correction?.applied)
            training.changes.forEach((c) => (c.applied = false));
          training.changes = training.changes.filter((c) => c.id !== item.id);
          if (category)
            training.changes.unshift({
              id: item.id,
              title: item.title,
              category,
              original: item.result.category,
              applied: false,
              updated: item.created,
            });
          training.revision++;
          return reply(trainingState());
        }
        if (action === "cancel") {
          item.status = "canceled";
          return reply(item);
        }
        if (action === "delete") {
          runs = runs.filter((r) => r !== item);
          return reply({ ok: true });
        }
        if (action === "import") {
          imported = true;
          return reply({ id: 1, duplicate: false });
        }
      }
      const file = u === "/" ? "index.html" : u.slice(1);
      assert.match(file, /^[\w.-]+$/);
      return route.fulfill({ path: path.join(web, file) });
    });
    const text = (sel) => p.locator(sel).innerText();
    const has = async (sel, value) => {
      await p.locator(sel).filter({ hasText: value }).first().waitFor();
    };
    async function resize(width) {
      await p.setViewportSize({ width, height: width < 600 ? 844 : 940 });
      await p.evaluate(() => document.fonts.ready);
      const failures = await p.evaluate(() =>
        [
          document.documentElement,
          ...document.querySelectorAll(
            "header,.wc-entry,.wc-tabs,.wc-analysis,.wc-summary,#site-form,#modal[open],.wc-commands",
          ),
        ]
          .filter((el) => el.scrollWidth > el.clientWidth + 2)
          .map((el) => [
            el.className || el.nodeName,
            el.scrollWidth,
            el.clientWidth,
          ]),
      );
      assert.deepEqual(
        failures,
        [],
        String(width) + "px " + JSON.stringify(failures),
      );
    }
    await p.goto(origin);
    await p.waitForSelector("[data-page=web]");
    await p.click("#check-site");
    await p.waitForSelector(".wc-guide");
    assert.match(p.url(), /page=web/);
    await saveShot("new");
    await p.click("#site-training");
    await has("#modal", "아직 저장한 수정이 없습니다");
    assert.equal(await p.isDisabled("#site-fit"), true);
    assert.equal(await p.isDisabled("#site-reset"), true);
    await p.keyboard.press("Escape");
    assert.ok(await p.isHidden("#site-learned-only"));
    await p.click("#site-help");
    await has("#modal", "Playwright");
    await has("#modal", "AI 교차 확인");
    await has("#modal", "유사 화면");
    await has("#modal", "다중 유형");
    await p.keyboard.press("Escape");
    await p.goBack();
    await p.waitForSelector("#check-site");
    await p.click("[data-page=web]");
    await p.waitForSelector(".wc-guide");
    await p.fill("#site-url", "localhost:3000");
    await p.press("#site-url", "Enter");
    await has("#site-notice", "로컬 주소 허용");
    assert.equal(requests.length, 0);
    await p.check("#site-local");
    await p.uncheck("#site-full");
    assert.ok(!(await p.isChecked("#site-verify")));
    await p.check("#site-verify");
    await has("#site-verify-info", "더 걸립니다");
    await p.uncheck("#site-ai");
    assert.ok(await p.isDisabled("#site-verify"));
    assert.ok(!(await p.isChecked("#site-verify")));
    assert.ok(await p.isHidden("#site-verify-info"));
    await p.check('[name="device"][value="mobile"]');
    await p.fill("#site-expect", "검색");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests[0], [
      "/api/sites",
      {
        device: "mobile",
        url: "http://localhost:3000",
        allowLocal: true,
        full: false,
        useAI: false,
        verifyAI: false,
        expectText: "검색",
      },
    ]);
    await p.click("#site-cancel");
    await has("#site-out", "취소");
    await p.click("#site-delete");
    await p.click("#confirm");
    await p.waitForSelector(".wc-guide");
    assert.equal(runs.length, 0);
    await p.uncheck("#site-local");
    await p.check("#site-full");
    await p.check('[name="device"][value="desktop"]');
    await p.check("#site-ai");
    assert.ok(!(await p.isChecked("#site-verify")));
    await p.check("#site-verify");
    await p.fill("#site-url", complete.url);
    await p.fill("#site-expect", "여행 계획");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const first = runs[0].id;
    assert.equal(requests.at(-1)[1].verifyAI, true);
    Object.assign(runs[0], complete, {
      id: first,
      result: {
        ...result,
        classifier: "viewport-intent-v2",
        crossCheck: { category: "대시보드", status: "disagree" },
      },
    });
    await p.waitForSelector("#site-detail");
    await has(".wc-cross", "검토 필요");
    await has(".wc-cross", "기본 ‘목록’ · 교차 ‘대시보드’");
    await p.click(".wc-times summary");
    await has(".wc-times", "Qwen 합계");
    await has(
      ".wc-times .wc-lines>div:has-text('기본 분류 방식')",
      "보이는 영역과 주 작업",
    );
    await has(
      ".wc-times .wc-lines>div:has-text('교차 확인 방식')",
      "원본 화면과 DOM 요약",
    );
    await p.click(".wc-times summary");
    await has("#site-history-button", "AI 교차 확인");
    assert.equal(imported, false);
    assert.equal(await p.inputValue("#site-url"), "https://example.org/plan");
    assert.equal((await text("#site-history-button")).includes("lang="), false);
    assert.match(await text(".wc-scores"), /82/);
    await has(".wc-assert", "문구 확인");
    await has("#site-detail", "img.cover");
    await saveShot("desktop");
    for (const w of [320, 390, 600, 660, 768, 900, 901, 1040, 1300]) {
      await resize(w);
      if (w === 390 || w === 901) await saveShot(String(w));
    }
    await p.click(".wc-preview");
    await p.waitForSelector("#modal.wc-zoom img");
    await p.keyboard.press("Escape");
    await p.focus("#site-tab-issues");
    await p.keyboard.press("ArrowRight");
    await has("#site-detail", "가로 넘침");
    assert.equal(
      await p.getAttribute("#site-tab-dom", "aria-selected"),
      "true",
    );
    await p.keyboard.press("ArrowRight");
    await has("#site-detail", "도시 선택");
    await has("#site-detail", "직접 확인");
    await has("#site-detail", "차단한 전송 요청");
    await p.keyboard.press("End");
    await has("#site-detail", "2.54초");
    await has("#site-detail", "LCP");
    await has("#site-detail", "0.0214");
    await p.reload();
    await p.waitForSelector("#site-detail");
    assert.equal(await p.inputValue("#site-expect"), "여행 계획");
    const dl = p.waitForEvent("download");
    await p.click("#site-export");
    const file = await dl,
      json = JSON.parse(await fs.readFile(await file.path(), "utf8"));
    assert.equal(json.url, "https://example.org/plan");
    assert.equal(json.result.finalUrl, json.url);
    assert.equal(json.verifyAI, true);
    assert.deepEqual(json.result.crossCheck, runs[0].result.crossCheck);
    assert.ok(await p.isChecked("#site-verify"));
    await p.uncheck("#site-verify");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.equal(requests.at(-1)[1].expectText, "여행 계획");
    assert.equal(requests.at(-1)[1].verifyAI, true);
    const second = runs[0].id;
    Object.assign(runs[0], complete, {
      id: second,
      result: {
        ...result,
        classifier: "full-dom-v1",
        crossCheck: { category: "목록", status: "agree" },
        lighthouse: {
          ...result.lighthouse,
          performance: 89,
          seo: null,
          lcp: 1400,
        },
      },
    });
    await p.waitForSelector("#site-compare");
    await has(".wc-cross", "교차 확인 · 일치");
    await has(".wc-cross", "‘목록’");
    await p.click(".wc-times summary");
    await has(
      ".wc-times .wc-lines>div:has-text('기본 분류 방식')",
      "원본 화면과 DOM 요약",
    );
    await has(
      ".wc-times .wc-lines>div:has-text('교차 확인 방식')",
      "보이는 영역과 주 작업",
    );
    await p.click("#site-compare");
    await has("#site-diff", "AI 교차 확인");
    await has("#site-diff", "대시보드 · 검토 필요");
    await has("#site-diff", "목록 · 일치");
    await has("#site-diff", "+7");
    await has("#site-diff", "−1.14초");
    await resize(320);
    await p.keyboard.press("Escape");
    await p.click("#site-history-button");
    await p
      .getByRole("option")
      .filter({ hasText: "#" + first + " ·" })
      .click();
    await has(".wc-scores", "82");
    await p.click("#site-import");
    await p.waitForSelector("#viewer[open]");
    assert.equal(imported, true);
    assert.match(p.url(), /tab=ai/);
    await p.keyboard.press("Escape");
    await p.waitForSelector("#viewer[open]", { state: "hidden" });
    assert.match(p.url(), new RegExp("page=web&run=" + first));
    await p.waitForSelector("#site-detail");
    assert.ok(!requests.some(([path]) => path.startsWith("/api/ai")));
    const attack = '<img src=x onerror="alert(2)">';
    runs[1].result = {
      ...result,
      crossCheck: { status: "unavailable", category: null },
      status: 403,
      title: attack,
      lighthouse: null,
      assertion: { passed: false, text: attack },
      warning: "접근 제한",
      issues: [
        {
          source: "DOM",
          level: "warning",
          detail: attack,
          title: attack,
          fix: attack,
          selector: attack + "z".repeat(300),
        },
      ],
    };
    runs[1].hasParams = true;
    await p.reload();
    await has("#site-out", "HTTP 403");
    await has(".wc-cross", "기본 추정은 목록");
    await has(".wc-cross", "확인 불가");
    const before = requests.length;
    await p.click("#site-rerun");
    await has("#site-address-info", "전체 주소");
    assert.equal(requests.length, before);
    assert.equal(await p.evaluate(() => document.activeElement.id), "site-url");
    await has(".wc-warning", "접근 제한");
    await has(".wc-assert", "문구 미확인");
    assert.equal(await p.locator("#site-detail img").count(), 0);
    await resize(320);
    await p.click("#site-tab-lighthouse");
    await has("#site-detail", "가져오지 못했습니다");
    runs[1].status = "failed";
    runs[1].error = "서버 응답 시간 초과";
    runs[1].result = null;
    ready = false;
    aiReady = false;
    await p.reload();
    await has("#site-out", "시간 초과");
    await has("#site-config", "설치하세요");
    assert.ok(await p.isDisabled("#site-run"));
    assert.ok(await p.isDisabled("#site-verify"));
    assert.ok(!(await p.isChecked("#site-verify")));
    assert.ok(await p.isDisabled("#site-rerun"));
    assert.equal(await p.locator("#site-export").count(), 0);
    await p.click("#site-delete");
    await p.click("#confirm");
    await has(".wc-scores", "89");
    assert.ok(await p.isHidden("#site-address-info"));
    ready = true;
    aiReady = true;
    learningReady = true;
    const neighbors = [
      {
        id: "1234567890abcdef",
        title: "여행 기록",
        category: "목록",
        similarity: 0.723,
      },
      { id: "../../bad", title: "숨김", category: "목록", similarity: 1 },
      {
        id: "000000000000001a",
        title: attack + "A".repeat(160),
        category: "상세",
        similarity: 0.701,
      },
      {
        id: "fedcba0987654321",
        title: "여행사",
        category: "홈",
        similarity: 0.669,
      },
      {
        id: "ffffffffffffffff",
        title: "목록 밖",
        category: "목록",
        similarity: 0.311,
      },
    ];
    const learning = {
      model: "예시 모델",
      count: 112,
      category: "상세",
      ms: 43,
      mode: "assist",
      qwen: "목록",
      neighbors,
    };
    runs[0].result = { ...runs[0].result, learning, trainingCount: 2 };
    await p.reload();
    await has(".wc-learning summary", "유사 화면 3장");
    await has(".wc-cross", "Qwen 교차 확인 · 일치");
    await has(".wc-cross-reference", "‘상세’ (참고용)");
    await has(".wc-cross-reference", "Qwen 기본 결과와 다릅니다");
    assert.equal(references.length, 0);
    await p.press("#site-correct", "Enter");
    const choices = p.locator("#site-correction-choices input");
    await choices.first().waitFor();
    assert.equal(await choices.count(), 10);
    assert.ok(await p.isDisabled('input[name=correction][value="목록"]'));
    assert.ok(await p.isDisabled("#site-save-correction"));
    await choices.first().focus();
    await p.keyboard.press("ArrowRight");
    assert.equal(
      await p.inputValue("#site-correction-choices input:checked"),
      "상세",
    );
    await saveShot("correction");
    await resize(320);
    await saveShot("correction-320");
    await p.click("#site-save-correction");
    await has(".wc-change-list", "목록 → 상세");
    await has(".wc-change-list", "반영 대기");
    await saveShot("training-320");
    assert.deepEqual(requests.at(-1), [
      "/api/sites/" + runs[0].id + "/correction",
      { category: "상세", revision: 0 },
    ]);
    await p.keyboard.press("Escape");
    await has("#site-correction-status", "수정 · 상세 · 반영 대기");
    await has(".wc-cross", "‘목록’");
    await p.reload();
    await has("#site-correction-status", "반영 대기");
    await p.click("#site-correct");
    await p.check('input[name=correction][value="도구"]');
    await p.click("#site-save-correction");
    await has(".wc-change-list", "목록 → 도구");
    assert.equal(await p.locator(".wc-change-list li").count(), 1);
    trainingError = true;
    await p.click("#site-fit");
    await has("#site-training-error", "다른 곳에서 수정");
    trainingError = false;
    await p.click("#site-training-error button");
    await p.click("#site-fit");
    await has("#site-training-progress", "재학습 중");
    await has("#site-training-progress", "Optuna");
    assert.ok(
      await p.locator("#site-training-body").evaluate((el) => el.inert),
    );
    await has("#site-training-progress", "기존 모델을 유지했습니다");
    await has("#site-training-progress", "반영 대기");
    await has(".wc-change-list", "반영 대기");
    await has(".wc-experiment[data-decision=rejected]", "기존 유지");
    await has(".wc-experiment tbody tr:last-child td[data-trend=down]", "-1");
    assert.ok(await p.isDisabled("#site-reset"));
    assert.ok(training.dirty && !training.active);
    await p.press(".wc-run-details summary", "Enter");
    await has(".wc-run-details", training.experiments[0].runId);
    await has(".wc-run-details", "1.43초");
    await resize(320);
    await saveShot("gate-rejected");
    await has(".wc-validation caption", "고정 검증 · 17장");
    await p.press(".wc-tuning > summary", "Enter");
    await has(".wc-tuning", "Optuna 자동 탐색 · 40회 · 2.75초");
    await has(".wc-tuning", "설정 선택에 사용한 화면 23장");
    assert.equal(await p.locator(".wc-folds").count(), 0);
    assert.doesNotMatch(await text(".wc-tune-params"), /Qwen 보정 강도/);
    await has(".wc-tuning", "1번째 시도 · Trial #0");
    await has(".wc-tune-params", "2.151");
    assert.deepEqual(
      await p.locator(".wc-tune-scores tbody tr > *").allTextContents(),
      [
        "자동 분류 · 평균 재현율",
        "71.3%",
        "40%",
        "자동 분류 · 정확도",
        "82%",
        "30%",
        "단독 분류 · 평균 재현율",
        "69%",
        "20%",
        "단독 분류 · 정확도",
        "77%",
        "10%",
      ],
    );
    await has(".wc-tuning", "종합 점수 0.7462");
    await p.locator(".wc-tune-scores").scrollIntoViewIfNeeded();
    await resize(320);
    await saveShot("score-mobile");
    await p.press(".wc-class-weights > summary", "Enter");
    assert.equal(await p.locator(".wc-class-weights tbody tr").count(), 10);
    await has(
      ".wc-class-weights tbody tr:has-text('도구') td:last-child",
      "1.7567",
    );
    await has(".wc-class-weights tbody tr:has-text('기타') td:last-child", "—");
    await resize(320);
    await p.locator(".wc-class-weights").scrollIntoViewIfNeeded();
    await saveShot("tuning-mobile");
    await p.keyboard.press("Escape");
    training.validationReady = false;
    await p.click("#site-training");
    await has("#site-validation-notice", "검증을 실행할 수 없어");
    await has("#site-validation-notice", "./setup.sh");
    assert.ok(await p.isDisabled("#site-fit"));
    await p.keyboard.press("Escape");
    delete training.validationReady;
    const priorRuns = training.experiments;
    delete training.experiments;
    await p.click("#site-training");
    await has("#site-validation-notice", "서버를 업데이트");
    assert.ok(await p.isDisabled("#site-fit"));
    await p.keyboard.press("Escape");
    training.experiments = priorRuns;
    training.validationReady = true;
    rejectMode = "auto";
    await p.click("#site-training");
    await p.click("#site-fit");
    await has(
      "#site-experiments > .wc-experiment tbody tr:first-child td[data-trend=down]",
      "-1",
    );
    assert.ok(training.dirty && !training.active);
    rejectMode = null;
    await p.click("#site-fit");
    await has("#site-training-progress", "검증을 통과했습니다");
    await has(
      "#site-experiments > .wc-experiment[data-decision=accepted]",
      "적용",
    );
    await has(".wc-change-list", "반영됨");
    await has(".wc-unlearn", "기본 모델");
    await p.press(".wc-past > summary", "Enter");
    await p.locator(".wc-past .wc-experiment > summary").first().click();
    await has(".wc-past .wc-experiment tbody tr:first-child", "11/17");
    assert.equal(
      await p.locator(".wc-past .wc-experiment[open] .wc-tuning").count(),
      0,
    );
    await p.click(".wc-past > summary");
    assert.ok(await p.isDisabled("#site-fit"));
    await resize(1320);
    await saveShot("training");
    await p.click("#site-experiments > .wc-experiment .wc-tuning > summary");
    await has(
      "#site-experiments > .wc-experiment .wc-tuning",
      "18번째 시도 · Trial #17",
    );
    await p
      .locator("#site-experiments > .wc-experiment .wc-tuning")
      .scrollIntoViewIfNeeded();
    await saveShot("tuning-desktop");
    const recent = p.locator("#site-experiments > .wc-experiment");
    const folds = recent.locator(".wc-folds");
    assert.match(
      await recent.innerText(),
      /도메인별 5겹 교차 검증 · 화면 25장/,
    );
    assert.match(await recent.innerText(), /Qwen 보정 강도/);
    assert.equal(
      await recent.locator(".wc-tune-params dd").last().innerText(),
      "0.26",
    );
    await folds.locator("summary").press("Enter");
    assert.match(await folds.innerText(), /Qwen 보정 10\/25장/);
    assert.match(await folds.innerText(), /0.15 이상/);
    assert.equal(await folds.locator("tbody tr").count(), 5);
    assert.deepEqual(await folds.locator("tfoot td").allTextContents(), [
      "—",
      "25",
      "20",
      "18",
      "10",
    ]);
    await resize(320);
    await folds.scrollIntoViewIfNeeded();
    await saveShot("cross-validation");
    await recent.locator(".wc-class-weights summary").click();
    assert.match(await recent.innerText(), /기본 화면 170장/);
    await resize(1320);
    await p.click(".wc-change-open");
    await has("#site-correction-status", "반영됨");
    await p.click("#site-delete");
    await has("#modal", "기본 모델");
    await p.keyboard.press("Escape");
    await p.click("#site-correction-status");
    await p.click("#site-reset");
    await has("#site-training-progress", "기본 모델로 복원했습니다");
    assert.equal(await p.locator(".wc-experiment").count(), 3);
    await has(".wc-change-list", "반영 대기");
    await p.click(".wc-undo");
    await has("#modal", "아직 저장한 수정이 없습니다");
    assert.deepEqual(requests.at(-1)[1], {
      category: null,
      revision: training.revision - 1,
    });
    await p.keyboard.press("Escape");
    assert.ok(await p.isHidden("#site-correction-status"));
    training.busy = true;
    await p.click("#site-training");
    await has("#site-training-progress", "다른 작업");
    training.busy = false;
    await p.waitForSelector('#site-training-body[aria-busy="false"]');
    await p.keyboard.press("Escape");
    await p.check("#site-learned-only");
    assert.ok(await p.isDisabled("#site-verify"));
    assert.ok(!(await p.isChecked("#site-verify")));
    await has("#site-learned-info", "교차 확인");
    await p.uncheck("#site-ai");
    assert.ok(await p.isHidden("#site-learned-only"));
    assert.ok(!(await p.isChecked("#site-learned-only")));
    await p.check("#site-ai");
    await p.check("#site-verify");
    await p.press(".wc-learning summary", "Enter");
    await has(".wc-learning", "학습 화면 112장");
    await has(".wc-learning", "검사 당시 반영한 수정 2건");
    await has(".wc-learning", "Qwen이 ‘목록’");
    await has(".wc-learning", "학습 모델 · 상세");
    const matches = p.locator(".wc-match");
    assert.equal(await matches.count(), 3);
    assert.match(await matches.first().innerText(), /유사도 72.3%/);
    await p.waitForFunction(() =>
      [...document.querySelectorAll(".wc-match img")].every(
        (i) => i.naturalWidth,
      ),
    );
    assert.equal(references.length, 3);
    await p.keyboard.press("Tab");
    assert.ok(
      await matches.first().evaluate((el) => el === document.activeElement),
    );
    await p.keyboard.press("Enter");
    await has("#modal", "유사 화면 · 여행 기록");
    assert.equal(
      await p.locator("#modal img").getAttribute("src"),
      references.find((x) => x.endsWith(neighbors[0].id)),
    );
    await p.keyboard.press("Escape");
    await matches.nth(1).click();
    assert.equal(await p.locator("#modal img").count(), 1);
    await resize(320);
    await p.keyboard.press("Escape");
    for (const width of [320, 390, 770, 901, 1320]) {
      await resize(width);
      await saveShot("similar-" + width);
    }
    await p.click(".wc-learning summary");
    await p.click(".wc-learning summary");
    await p.click(".wc-times summary");
    await has(".wc-times", "AI 합계");
    assert.equal(references.length, 3);
    const exported = p.waitForEvent("download");
    await p.click("#site-export");
    const saved = JSON.parse(
      await fs.readFile(await (await exported).path(), "utf8"),
    );
    assert.deepEqual(saved.result.learning, learning);
    runs[0].verifyAI = false;
    runs[0].result = {
      ...result,
      classifier: "visual-hybrid-v1",
      learning: { ...learning, mode: "hybrid", neighbors: neighbors.slice(-1) },
    };
    await p.reload();
    await has(".wc-type", "AI 유형 추정 · 목록");
    const duplicate = { id: 1024, category: "도구", applied: true };
    runs[0].duplicateCorrection = duplicate;
    training.changes = [{ ...duplicate, title: "기존 검사", original: "목록" }];
    const noChange = requests.length;
    await p.click("#site-correct");
    await has(".wc-duplicate", "같은 캡처");
    assert.ok(await p.isChecked('input[name=correction][value="도구"]'));
    assert.ok(await p.isDisabled("#site-save-correction"));
    await p.click("#site-duplicate-manage");
    await has(".wc-change-list", "기존 검사");
    await p.keyboard.press("Escape");
    assert.equal(requests.length, noChange);
    await p.click("#site-correct");
    await p.check('input[name=correction][value="기타"]');
    await has("#site-replace-notice", "기본 모델");
    assert.ok(await p.isDisabled("#site-save-correction"));
    await p.check("#site-replace-confirm");
    await p.check('input[name=correction][value="도구"]');
    assert.ok(await p.isDisabled("#site-save-correction"));
    assert.ok(await p.isHidden("#site-replace-notice"));
    await p.check('input[name=correction][value="상세"]');
    assert.ok(!(await p.isChecked("#site-replace-confirm")));
    await resize(320);
    await saveShot("replace");
    await p.check("#site-replace-confirm");
    await p.click("#site-save-correction");
    await has(".wc-change-list", "반영 대기");
    assert.equal(requests.at(-1)[1].replaceId, duplicate.id);
    assert.equal(training.changes.length, 1);
    assert.equal(training.active, 0);
    await has(".wc-change-list", "목록 → 상세");
    await p.keyboard.press("Escape");
    await p.click("#site-correct");
    await p.click("#site-remove-correction");
    await has("#modal", "수정을 철회했습니다");
    await p.keyboard.press("Escape");
    await p.click(".wc-learning summary");
    await has(".wc-learning", "학습 모델의 판단");
    await p.waitForSelector(".wc-match:disabled");
    await has(".wc-match", "미리보기 없음");
    await p.check("#site-learned-only");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    assert.equal(requests.at(-1)[1].learnedOnly, true);
    assert.equal(requests.at(-1)[1].useAI, true);
    assert.equal(requests.at(-1)[1].verifyAI, false);
    Object.assign(runs[0], { status: "done", stage: "완료" });
    runs[0].result = {
      ...result,
      classifier: "visual-index-v1",
      learning: {
        ...learning,
        mode: "primary",
        qwen: null,
        category: "목록",
        neighbors: [],
      },
    };
    await p.reload();
    await p.click(".wc-learning summary");
    await has(".wc-learning", "비교할 화면이 없습니다");
    assert.ok(await p.isChecked("#site-learned-only"));
    assert.ok(await p.isDisabled("#site-verify"));
    await has("#site-history-button", "학습 모델만");
    await resize(320);
    await saveShot("learned-only");
    await p.click(".wc-times summary");
    await has(".wc-times", "학습 모델");
    assert.doesNotMatch(await text("#site-out"), /Qwen/);
    assert.ok(await p.isHidden("#site-multi"));
    multiReady = true;
    await p.reload();
    await p.waitForSelector("#site-multi");
    assert.ok(!(await p.isChecked("#site-multi")));
    await p.uncheck("#site-learned-only");
    await p.check("#site-verify");
    await p.check("#site-multi");
    assert.ok(await p.isDisabled("#site-verify"));
    assert.ok(!(await p.isChecked("#site-verify")));
    await has("#site-multi-info", "347장");
    await p.uncheck("#site-ai");
    assert.ok(await p.isHidden("#site-multi"));
    assert.ok(!(await p.isChecked("#site-multi")));
    await p.check("#site-ai");
    await p.check("#site-multi");
    await p.check("#site-learned-only");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    assert.equal(requests.at(-1)[1].multiLabel, true);
    assert.equal(requests.at(-1)[1].learnedOnly, true);
    assert.equal(requests.at(-1)[1].verifyAI, false);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...result,
        categories: ["목록", "설정", "편집"],
        learning: {
          ...learning,
          mode: "primary",
          category: "목록",
          multiId: "multi-v1",
          model: "Vision · Multi-label Ridge",
          count: 347,
          qwen: null,
        },
      },
    });
    await p.reload();
    await has(".wc-multi", "대표 유형 · 목록");
    await has(".wc-additional", "설정 · 편집");
    await has("#site-history-button", "다중 유형");
    assert.ok(await p.isChecked("#site-multi"));
    await p.click("#site-correct");
    await has("#modal", "개인화 모델에만");
    await p.keyboard.press("Escape");
    for (const width of [320, 390, 780, 1180, 1320]) {
      await resize(width);
      await saveShot("multi-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "대표 유형");
    await has("#site-diff", "부가 유형");
    await has("#site-diff", "설정 · 편집");
    await p.keyboard.press("Escape");
    const multiDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const multiSaved = JSON.parse(
      await fs.readFile(await (await multiDownload).path(), "utf8"),
    );
    assert.equal(multiSaved.multiLabel, true);
    assert.deepEqual(multiSaved.result.categories, runs[0].result.categories);
    await p.uncheck("#site-multi");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.equal(requests.at(-1)[1].multiLabel, true);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: { ...runs[1].result, categories: ["목록"] },
    });
    assert.equal(requests.at(-1)[1].siglip, undefined);
    assert.ok(await p.isHidden("#site-siglip"));
    siglipReady = true;
    await p.reload();
    await p.waitForSelector("#site-siglip");
    assert.ok(!(await p.isChecked("#site-siglip")));
    await p.check("#site-siglip");
    await has("#site-multi-info", "1,234장");
    assert.ok(await p.isDisabled("#site-verify"));
    await p.uncheck("#site-multi");
    assert.ok(await p.isHidden("#site-siglip"));
    await p.check("#site-multi");
    assert.ok(!(await p.isChecked("#site-siglip")));
    await p.check("#site-siglip");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const sigRequest = requests.at(-1)[1];
    assert.ok(
      sigRequest.multiLabel && sigRequest.siglip && sigRequest.learnedOnly,
    );
    assert.equal(sigRequest.verifyAI, false);
    assert.equal(sigRequest.semantic, undefined);
    assert.ok(await p.isHidden("#site-semantic"));
    const sigResult = {
      ...runs[1].result,
      learning: {
        ...runs[1].result.learning,
        model: "SigLIP · Web Ridge",
        multiId: "web-v1",
        siglipId: "sig-v1",
        count: 1234,
      },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: sigResult,
    });
    await p.reload();
    await has("#site-history-button", "SigLIP");
    assert.ok(await p.isChecked("#site-siglip"));
    await p.click(".wc-times summary");
    await has(".wc-times", "sig-v1");
    for (const width of [320, 390, 780, 1180, 1320]) {
      await resize(width);
      const modelLabels = p.locator("#site-multi-choices label span");
      assert.deepEqual(
        await modelLabels.evaluateAll((labels) =>
          labels.map((el) => {
            const range = document.createRange();
            range.selectNodeContents(el);
            return new Set(
              [...range.getClientRects()].map((rect) => Math.round(rect.top)),
            ).size;
          }),
        ),
        [1, 1],
      );
      await saveShot("siglip-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "SigLIP");
    await has("#site-diff", "부가 유형");
    await p.keyboard.press("Escape");
    const sigDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const sigSaved = JSON.parse(
      await fs.readFile(await (await sigDownload).path(), "utf8"),
    );
    assert.ok(sigSaved.siglip && sigSaved.multiLabel);
    assert.equal(sigSaved.result.learning.siglipId, "sig-v1");

    // Image-text scoring is opt-in even when new weights are installed.
    semanticReady = true;
    await p.reload();
    await p.waitForSelector("#site-semantic");
    assert.ok(!(await p.isChecked("#site-semantic")));
    await has("#site-multi-info", "1,234장");
    await p.check("#site-semantic");
    await has("#site-multi-info", "1,346장");
    await p.check("#site-regular");
    assert.ok(await p.isHidden("#site-semantic"));
    assert.ok(!(await p.isChecked("#site-semantic")));
    await p.check("#site-siglip");
    await p.check("#site-semantic");
    await p.uncheck("#site-ai");
    assert.ok(await p.isHidden("#site-semantic"));
    assert.ok(!(await p.isChecked("#site-semantic")));
    await p.check("#site-ai");
    await p.check("#site-multi");
    await p.check("#site-siglip");
    await p.check("#site-semantic");
    await p.check("#site-learned-only");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const semanticRequest = requests.at(-1)[1];
    assert.ok(
      semanticRequest.multiLabel &&
        semanticRequest.siglip &&
        semanticRequest.semantic &&
        semanticRequest.learnedOnly,
    );
    assert.equal(semanticRequest.verifyAI, false);
    assert.equal(semanticRequest.focus, undefined);
    assert(await p.isHidden("#site-focus"));
    const semanticInfo = {
      prompts: 60,
      weight: 0.3,
      textId: "text-v1",
      matches: [
        { category: "대시보드", similarity: 0.283085 },
        { category: "설정", similarity: 0.203 },
        { category: "편집", similarity: -0.12 },
      ],
    };
    const semanticResult = {
      ...sigResult,
      learning: {
        ...sigResult.learning,
        model: "SigLIP · Image + Text",
        count: 1346,
        semantic: semanticInfo,
      },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: semanticResult,
    });
    await p.reload();
    await has("#site-history-button", "이미지·텍스트 비교");
    await has(".wc-multi", "대표 유형 · 목록");
    await has(".wc-semantic", "설명 60개");
    await has(".wc-semantic", "평균 코사인 유사도");
    await has(".wc-semantic", "분류 확률");
    assert.deepEqual(await p.locator(".wc-semantic li").allInnerTexts(), [
      "대시보드 0.2831",
      "설정 0.2030",
      "편집 -0.1200",
    ]);
    assert.ok(await p.isChecked("#site-semantic"));
    await p.click(".wc-times summary");
    await has(".wc-times", "text-v1");
    for (const width of [320, 390, 780, 1180, 1320]) {
      await resize(width);
      await saveShot("semantic-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "설명 유사도 1위");
    await has("#site-diff", "대시보드 · 0.2831");
    await p.keyboard.press("Escape");
    const semanticDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const semanticSaved = JSON.parse(
      await fs.readFile(await (await semanticDownload).path(), "utf8"),
    );
    assert.ok(
      semanticSaved.semantic &&
        semanticSaved.siglip &&
        semanticSaved.multiLabel,
    );
    assert.deepEqual(semanticSaved.result.learning.semantic, semanticInfo);

    focusReady = true;
    await p.reload();
    await p.waitForSelector("#site-focus");
    assert(!(await p.isChecked("#site-focus")));
    await p.check("#site-focus");
    await has("#site-multi-model", "2,345장");
    await p.uncheck("#site-semantic");
    assert(await p.isHidden("#site-focus"));
    assert(!(await p.isChecked("#site-focus")));
    await p.check("#site-semantic");
    await p.check("#site-focus");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const focusRequest = requests.at(-1)[1];
    assert.deepEqual(focusRequest, { ...semanticRequest, focus: true });
    const focusInfo = {
      modal: true,
      foreground: "설정",
      background: "목록",
      hardPairs: 3142,
      modelId: "focus-v1",
      reason: "모달 <b>차단</b>",
      secondary: [
        { category: "도구", score: 0.2542, threshold: 0.19 },
        null,
        { category: "설정", score: 0, threshold: 0.3 },
      ],
    };
    const focusedResult = {
      ...semanticResult,
      learning: { ...semanticResult.learning, focus: focusInfo },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: focusedResult,
    });
    await p.reload();
    await has("#site-history-button", "모달 분리·대조 학습");
    await has(".wc-focus", "활성 모달 · 설정 / 배경 · 목록");
    await has(".wc-focus", "모달 <b>차단</b>");
    assert.equal(await p.locator("#site-review-confirm").count(), 0);
    assert(await p.isChecked("#site-focus"));
    await p.click(".wc-focus summary");
    await has(".wc-focus", "분류 확률");
    await has(".wc-focus", "0.2542");
    assert.equal(await p.locator(".wc-focus tbody tr").count(), 2);
    await p.click(".wc-times summary");
    await has(".wc-times", "focus-v1");
    await has(".wc-times", "3,142개");
    for (const width of [320, 390, 780, 1180, 1320]) {
      await resize(width);
      await saveShot("focus-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "활성 모달 · 설정 / 배경 · 목록");
    await p.keyboard.press("Escape");
    const focusDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const savedFocus = JSON.parse(
      await fs.readFile(await (await focusDownload).path(), "utf8"),
    );
    assert(savedFocus.focus);
    assert.deepEqual(savedFocus.result.learning.focus, focusInfo);
    assert(await p.isHidden("#site-regions"));
    assert(await p.isHidden("#site-review-queue"));
    regionsReady = true;
    await p.reload();
    await p.waitForSelector("#site-regions");
    assert(!(await p.isChecked("#site-regions")));
    await p.check("#site-regions");
    await has("#site-multi-model", "3,456장");
    await p.uncheck("#site-focus");
    assert(await p.isHidden("#site-regions"));
    assert(!(await p.isChecked("#site-regions")));
    await p.check("#site-focus");
    await p.check("#site-regions");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const regionRequest = requests.at(-1)[1];
    assert.deepEqual(regionRequest, { ...focusRequest, regions: true });
    const regionInfo = {
      modelId: "regions-v1",
      activeCount: 115,
      ms: 16,
      frames: 2,
      shadows: 1,
      uncertainty: 0.84,
      review: true,
      items: [
        {
          kind: "main",
          source: "document",
          category: "목록",
          primary: false,
          box: [0, 0, 1, 1],
        },
        {
          kind: "dialog",
          source: "iframe",
          category: "설정",
          primary: true,
          box: [0.2, 0.25, 0.6, 0.5],
        },
        {
          kind: "shadow",
          source: "shadow",
          category: "위젯 <b>열기</b>",
          primary: false,
          box: [0.75, 0.7, 0.2, 0.25],
        },
        {
          kind: "aside",
          source: "document",
          category: null,
          primary: false,
          box: [0, 0, 0.1, 0.8],
        },
        null,
      ],
    };
    const regionResult = {
      ...focusedResult,
      learning: { ...focusedResult.learning, regions: regionInfo },
    };
    const regionId = runs[0].id;
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: regionResult,
      confirmed: false,
    });
    reviewQueue = [{ id: regionId, uncertainty: 0.84 }];
    await p.reload();
    await has("#site-history-button", "영역별 분석");
    assert(await p.isChecked("#site-regions"));
    await has(".wc-regions", "검토 추천 · 불확실성 0.84");
    await has(".wc-regions", "iframe 2개 · Shadow DOM 1개");
    await p.click(".wc-regions summary");
    await has('.wc-regions [aria-pressed="true"]', "주 영역 · 대화상자 · 설정");
    await has(".wc-regions", "미판정");
    await has(".wc-regions", "위젯 <b>열기</b>");
    assert.equal(await p.locator("[data-region]").count(), 4);
    const leftOffset = () =>
      p.locator(".wc-region-map i").evaluate((i) => i.style.left);
    assert.equal(await leftOffset(), "20%");
    await p.click('[data-region="2"]');
    assert.equal(await leftOffset(), "75%");
    await p.click(".wc-times summary");
    await has(".wc-times", "regions-v1");
    await has(".wc-times", "16ms");
    await has(".wc-times", "115장");
    await p.click("#site-review-queue summary");
    await has("#site-review-queue", "기존 개인화 모델");
    for (const width of [320, 390, 780, 1180, 1320]) {
      await resize(width);
      await saveShot("regions-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "Shadow DOM 1개");
    await p.keyboard.press("Escape");
    const reviewPath = "/api/sites/" + regionId + "/review";
    const beforeReview = training.revision;
    await has("#site-review-confirm", "확인 완료");
    await p.click("#site-review-confirm");
    await has("#site-review-confirm", "확인 철회");
    await has("#site-review-hint", "학습 자료는 추가되지 않았습니다");
    await p.waitForSelector("#site-review-queue", { state: "hidden" });
    assert.equal(await leftOffset(), "75%");
    assert.deepEqual(requests.at(-1), [reviewPath, { confirmed: true }]);
    await p.reload();
    await has("#site-review-confirm", "확인 철회");
    assert(await p.isHidden("#site-review-queue"));
    await p.click("#site-review-confirm");
    await has("#site-review-confirm", "확인 완료");
    await has("#site-review-queue summary", "1건");
    assert.deepEqual(requests.at(-1), [reviewPath, { confirmed: false }]);
    assert.equal(training.revision, beforeReview);
    assert(await p.isHidden("#site-intent"));
    intentReady = true;
    await p.reload();
    await p.waitForSelector("#site-intent");
    assert(!(await p.isChecked("#site-intent")));
    await p.check("#site-intent");
    await has("#site-multi-model", "4,567장");
    await p.uncheck("#site-regions");
    assert(await p.isHidden("#site-intent"));
    assert(!(await p.isChecked("#site-intent")));
    await p.check("#site-regions");
    await p.check("#site-intent");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const intentRequest = requests.at(-1)[1];
    assert.deepEqual(intentRequest, { ...regionRequest, intent: true });
    const intentInfo = {
      modal: true,
      purpose: "preferences",
      confidence: 0.8723,
      trainingCount: 4567,
      modalCount: 72,
      reviewedCount: 52,
      modelId: "intent-v1",
    };
    const intentResult = {
      ...regionResult,
      learning: { ...regionResult.learning, intent: intentInfo },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: intentResult,
    });
    await p.reload();
    await has("#site-history-button", "모달 목적·부가 유형 개선");
    assert(await p.isChecked("#site-intent"));
    await has(".wc-intent", "모달 목적 · 세부 설정");
    await has(".wc-intent", "목적 판정 점수 0.8723 / 1");
    await p.click(".wc-times summary");
    await has(".wc-times", "intent-v1");
    await has(".wc-times", "4,567장");
    await has(".wc-times", "행동 목적 예시");
    await has(".wc-times", "72장");
    await has(".wc-times", "52장");
    for (const width of [320, 390, 760, 1180, 1320]) {
      await resize(width);
      await saveShot("intent-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "세부 설정");
    await p.keyboard.press("Escape");
    const intentDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const intentSaved = JSON.parse(
      await fs.readFile(await (await intentDownload).path(), "utf8"),
    );
    assert(intentSaved.intent);
    assert.deepEqual(intentSaved.result.learning.intent, intentInfo);
    assert(await p.isHidden("#site-objects"));
    objectsReady = true;
    await p.reload();
    await p.waitForSelector("#site-objects");
    assert(!(await p.isChecked("#site-objects")));
    await p.check("#site-objects");
    await has("#site-multi-model", "5,678장");
    await p.uncheck("#site-intent");
    assert(await p.isHidden("#site-objects"));
    assert(!(await p.isChecked("#site-objects")));
    await p.check("#site-intent");
    await p.check("#site-objects");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const objectRequest = requests.at(-1)[1];
    assert.deepEqual(objectRequest, { ...intentRequest, objects: true });
    const objectInfo = {
      modelId: "objects-v1",
      trainingCount: 5678,
      positiveCount: 961,
      detectorCount: 13720,
      items: [
        { role: "toggle", score: 0.8926, box: [0.2, 0.4, 0.2, 0.1] },
        { role: "button", score: 0.874, box: [0.7, 0.4, 0.1, 0.1] },
        { role: "input", score: -1, box: [0.5, 0.8, 0.2, 0.1] },
        null,
      ],
      transition: {
        available: true,
        compared: true,
        before: "목록",
        after: "설정",
        reason: "matched",
        ms: 47,
        gapMs: 431,
        changed: 0.492,
      },
    };
    const objectResult = {
      ...intentResult,
      learning: { ...intentResult.learning, objects: objectInfo },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: objectResult,
    });
    await p.reload();
    await has("#site-history-button", "UI 객체·모달 전후 비교");
    assert(await p.isChecked("#site-objects"));
    await has(".wc-objects", "UI 객체 2개");
    await has(".wc-transition", "이전 배경 · 목록 → 모달 · 설정");
    await has(".wc-transition", "추가로 걸린 시간 47ms");
    await has(".wc-transition", "캡처 간격 431ms");
    await has(".wc-transition", "바뀐 픽셀 49.2%");
    await p.click(".wc-objects summary");
    await has(".wc-objects", "점수 0.8926");
    await has(".wc-objects", "버튼");
    assert.equal(await p.locator("[data-object-box]:visible").count(), 2);
    await p.click('[data-object="1"]');
    assert.equal(await p.locator("[data-object-box]:visible").count(), 1);
    assert.equal(
      await p
        .locator("[data-object-box].selected")
        .evaluate((el) => el.style.left),
      "70%",
    );
    await p.click(".wc-regions summary");
    await p.click('[data-region="2"]');
    assert.equal(
      await p
        .locator(".wc-regions .wc-region-map i")
        .evaluate((el) => el.style.left),
      "75%",
    );
    assert.equal(
      await p
        .locator("[data-object-box].selected")
        .evaluate((el) => el.style.left),
      "70%",
    );
    await p.click('[data-object="all"]');
    assert.equal(await p.locator("[data-object-box]:visible").count(), 2);
    await p.click(".wc-times summary");
    await has(".wc-times", "objects-v1");
    await has(".wc-times", "5,678장");
    await has(".wc-times", "961개");
    await has(".wc-times", "13,720개");
    for (const width of [320, 390, 760, 1180, 1320]) {
      await resize(width);
      await saveShot("objects-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "이전 배경 · 목록");
    await p.keyboard.press("Escape");
    const objectDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const objectSaved = JSON.parse(
      await fs.readFile(await (await objectDownload).path(), "utf8"),
    );
    assert(objectSaved.objects);
    assert.deepEqual(objectSaved.result.learning.objects, objectInfo);
    assert(await p.isHidden("#site-interactions"));
    interactionsReady = true;
    await p.reload();
    await p.waitForSelector("#site-interactions");
    assert(!(await p.isChecked("#site-interactions")));
    await p.check("#site-interactions");
    await has("#site-multi-model", "행동 4,621건");
    await p.uncheck("#site-objects");
    assert(await p.isHidden("#site-interactions"));
    assert(!(await p.isChecked("#site-interactions")));
    await p.check("#site-objects");
    await p.check("#site-interactions");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    const interactionRequest = requests.at(-1)[1];
    assert.deepEqual(interactionRequest, {
      ...objectRequest,
      interactions: true,
    });
    const interactionInfo = {
      modelId: "interactions-v1",
      trainingCount: 4621,
      personalCount: 7,
      personalSuggestions: [
        { category: "설정", score: 0.812 },
        null,
        { category: "비표시", score: 8 },
      ],
      screens: 2999,
      applied: true,
      mode: "offline-observe",
      ms: 724,
      reviewCandidates: ["도구", null, 12],
      items: [
        {
          event: "focus",
          role: "input",
          scope: "form",
          box: [0.2, 0.2, 0.4, 0.1],
          origin: "page",
          restored: true,
          task: "조건 검색",
          operation: "TYPE",
          next: "목록",
          score: 0.65,
          delta: { focus: 1, style: true, changed: true },
        },
        {
          event: "hover",
          role: "link",
          scope: "nav",
          box: [0.8, 0.2, 0.1, 0.1],
          origin: "page",
          restored: true,
          task: "누락",
          score: 1.8,
          delta: { changed: false },
        },
        {
          event: "details",
          role: "button",
          scope: "main",
          box: [0.3, 0.7, 0.2, 0.1],
          origin: "replica",
          restored: false,
          task: null,
          score: null,
          delta: { changed: true, expanded: 1, revealed: 3 },
        },
        { event: ["focus"] },
        null,
      ],
    };
    const interactionResult = {
      ...objectResult,
      learning: {
        ...objectResult.learning,
        objects: { ...objectInfo, reviewCandidates: ["숨겨질 제안"] },
        interactions: interactionInfo,
      },
    };
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: interactionResult,
    });
    await p.reload();
    await has("#site-history-button", "상호작용·부가 유형 재학습");
    assert(await p.isChecked("#site-interactions"));
    await has(".wc-interactions", "Playwright 탐색 3건 · 변화 2건 · 724ms");
    await has(".wc-interactions", "분류기 · 적용");
    await has(".wc-interactions", "내 시연 기반 추천 (7건) · 설정 0.812");
    await has(".wc-interactions", "자동 반영되지 않습니다");
    assert(
      !(await p.locator(".wc-interactions").innerText()).includes("비표시"),
    );
    await has(".wc-interactions", "학습 화면 2,999장");
    await has(".wc-interactions", "검토할 부가 유형 · 도구");
    assert(
      !(await p.locator(".wc-objects").innerText()).includes("숨겨질 제안"),
    );
    await p.click(".wc-interactions summary");
    await has(".wc-interactions", "조건 검색 0.650");
    await has(".wc-interactions", "예상 조작 · 입력");
    await has(".wc-interactions", "예상 다음 화면 · 목록");
    await has(".wc-interactions", "포커스 획득");
    await has(".wc-interactions", "연결을 끊은 원본");
    await has(".wc-interactions", "복사본");
    await has(".wc-interactions", "원상 복구 미확인");
    await has(".wc-interactions", "3개 나타남");
    await has(".wc-interactions", "관찰된 변화 없음");
    await has(".wc-interactions", "작업 미판정");
    assert(!(await p.locator(".wc-interactions").innerText()).includes("누락"));
    assert.equal(await p.locator("[data-interaction]").count(), 3);
    const marker = p.locator(".wc-interactions .wc-region-map i");
    assert.equal(await marker.evaluate((el) => el.style.left), "20%");
    await p.locator("[data-interaction]").last().click();
    assert.equal(await marker.evaluate((el) => el.style.left), "30%");
    assert.equal(
      await p.locator("[data-interaction]").last().getAttribute("aria-pressed"),
      "true",
    );
    await has(".wc-times", "interactions-v1");
    await has(".wc-times", "4,621건");
    for (const width of [320, 390, 760, 1180, 1320]) {
      await resize(width);
      await saveShot("interactions-" + width);
    }
    await p.click("#site-compare");
    await has("#site-diff", "검사 조건이 다릅니다");
    await has("#site-diff", "Playwright 탐색 3건");
    await p.keyboard.press("Escape");
    const interactionDownload = p.waitForEvent("download");
    await p.click("#site-export");
    const interactionSaved = JSON.parse(
      await fs.readFile(await (await interactionDownload).path(), "utf8"),
    );
    assert(interactionSaved.interactions);
    assert.deepEqual(
      interactionSaved.result.learning.interactions,
      interactionInfo,
    );
    await p.check("#site-regular");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], interactionRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...interactionResult,
        learning: {
          ...interactionResult.learning,
          interactions: {
            ...interactionInfo,
            items: [],
            applied: false,
            reviewCandidates: [],
            personalSuggestions: [],
          },
        },
      },
    });
    await p.reload();
    await has(".wc-interactions", "분류기 · 미적용");
    assert(
      !(await p.locator(".wc-interactions").innerText()).includes(
        "내 시연 기반 추천",
      ),
    );
    await has(".wc-interactions", "탐색한 동작이 없어");
    assert.equal(await p.locator(".wc-interactions summary").count(), 0);
    Object.assign(runs[0].result.learning.interactions, {
      reviewCandidates: ["설정"],
      settings: { score: 0.27, threshold: 0.285, candidate: false },
      relations: {
        description: "목록 조건 조정",
        nearResults: 2,
        responseEvents: 3,
        resultChanges: 1,
        changed: true,
        previous: "랜딩",
        final: "목록",
        skippedQwen: true,
      },
      fieldGroups: {
        choices: { groups: 1, options: 3 },
        choiceAnalysis: { groups: 1, options: 3 },
        purpose: {
          description: "검색어 입력",
          previous: 0.31,
          observation: { links: -1, removed: true },
        },
      },
    });
    await p.reload();
    await has(".wc-interactions", "설정 판정을 보류");
    await has(".wc-interactions", "단일 선택 항목 1개 · 선택지 3개");
    await has(".wc-interactions", "한 조건으로 계산했습니다.");
    await has(".wc-interactions", "결과 영역 주변의 조작 요소 2개");
    await has(".wc-interactions", "결과 영역 변화 1건");
    await has(".wc-interactions", "대표 유형을 랜딩에서 목록 유형으로");
    await has(".wc-interactions", "Qwen 호출을 생략했습니다.");
    Object.assign(runs[0].result.learning.interactions.relations, {
      changed: false,
      skippedQwen: false,
      retainedReview: true,
    });
    await p.reload();
    await has(".wc-interactions", "Qwen으로 다시 확인했습니다.");
    assert.doesNotMatch(
      await p.locator(".wc-interactions").innerText(),
      /Qwen 호출을 생략|대표 유형을 랜딩에서/,
    );
    await has(".wc-interactions", "입력 영역만 본 추정");
    await has(".wc-interactions", "링크 1개가 사라짐");
    assert.doesNotMatch(
      await p.locator(".wc-interactions").innerText(),
      /탐색한 동작이 없어|별도 설정 후보에서 제외/,
    );
    runs.shift();
    interactionsReady = false;
    await p.reload();
    await has(".wc-interactions", "Playwright 탐색 3건");
    assert(await p.isHidden("#site-interactions"));
    const interactionPosts = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "상호작용·부가 유형 재학습 모델");
    assert.equal(requests.length, interactionPosts);
    runs[0].result = objectResult;
    await p.reload();
    await has(".wc-multi", "상호작용 분석 결과가 없습니다.");
    runs.shift();
    await p.reload();
    await has(".wc-objects", "UI 객체 2개");
    assert.equal(await p.locator(".wc-interactions").count(), 0);

    await p.check("#site-regular");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], objectRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...objectResult,
        learning: {
          ...objectResult.learning,
          objects: {
            ...objectInfo,
            items: [],
            transition: {
              available: false,
              compared: false,
              reason: "already_modal",
              before: null,
              after: null,
              ms: 12,
            },
          },
        },
      },
    });
    await p.reload();
    await has(".wc-transition", "첫 화면부터 모달");
    await has(".wc-objects", "UI 객체 0개");
    assert.equal(await p.locator(".wc-objects summary").count(), 0);
    runs.shift();
    objectsReady = false;
    await p.reload();
    await has(".wc-objects", "UI 객체 2개");
    assert(await p.isHidden("#site-objects"));
    const objectPosts = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "UI 객체·모달 전후 비교 모델");
    assert.equal(requests.length, objectPosts);
    runs[0].result = intentResult;
    await p.reload();
    await has(".wc-multi", "UI 객체·모달 전후 비교 결과가 없습니다.");
    runs.shift();
    await p.reload();
    await has(".wc-intent", "모달 목적 · 세부 설정");
    assert.equal(await p.locator(".wc-objects").count(), 0);
    await p.check("#site-regular");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], intentRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...intentResult,
        learning: {
          ...intentResult.learning,
          focus: {
            ...focusInfo,
            modal: false,
            foreground: null,
            background: null,
            reason: "",
          },
          intent: {
            ...intentInfo,
            modal: false,
            purpose: null,
            confidence: null,
          },
        },
      },
    });
    await p.reload();
    await has(".wc-intent", "해당 없음");
    assert.equal(await p.locator(".wc-intent span").count(), 0);
    runs.shift();
    intentReady = false;
    await p.reload();
    await has(".wc-intent", "세부 설정");
    assert(await p.isHidden("#site-intent"));
    const intentPosts = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "모달 목적·부가 유형 개선 모델");
    assert.equal(requests.length, intentPosts);
    runs[0].result = regionResult;
    await p.reload();
    await has(".wc-multi", "모달 목적·부가 유형 개선 결과가 없습니다.");
    runs.shift();
    await p.reload();
    await has(".wc-regions", "불확실성 0.84");
    assert.equal(await p.locator(".wc-intent").count(), 0);
    await p.check("#site-regular");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], regionRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...regionResult,
        learning: {
          ...regionResult.learning,
          regions: { ...regionInfo, items: [], uncertainty: 0.65 },
        },
      },
    });
    reviewQueue.unshift({ id: runs[0].id, uncertainty: 0.65 });
    await p.reload();
    await has(".wc-regions", "영역 0개");
    assert.equal(await p.locator(".wc-regions details").count(), 0);
    await p.click("#site-review-queue summary");
    await has("#site-review-queue", "2건");
    await p.locator("[data-review]").first().click();
    await has(".wc-regions", "불확실성 0.84");
    assert.equal(
      await p
        .locator("#site-correct")
        .evaluate((el) => document.activeElement === el),
      true,
    );
    await p.click("#site-review-confirm");
    await has("#site-review-confirm", "확인 철회");
    await has("#site-review-queue summary", "1건");
    assert.equal(training.revision, beforeReview);
    await p.click("#site-correct");
    await has("#modal .wc-unlearn", "기존 개인화 모델");
    await p.check('input[name=correction][value="상세"]');
    await p.click("#site-save-correction");
    await has(".wc-change-list", "반영 대기");
    await p.keyboard.press("Escape");
    await has("#site-review-queue summary", "1건");
    assert.equal(
      await p.locator('[data-review="' + regionId + '"]').count(),
      0,
    );
    await has("#site-correction-status", "수정 · 상세");
    assert(await p.isHidden("#site-review-confirm"));
    assert(await p.isHidden("#site-review-hint"));
    assert.equal(runs.find((r) => r.id === regionId).confirmed, false);
    await p.click("#site-correct");
    await p.click("#site-remove-correction");
    await has("#modal", "수정을 철회했습니다");
    await p.keyboard.press("Escape");
    await has("#site-review-queue summary", "2건");
    assert.equal(
      await p.locator('[data-review="' + regionId + '"]').count(),
      1,
    );
    await has("#site-review-confirm", "확인 완료");
    regionsReady = false;
    reviewQueue = [];
    runs.shift();
    await p.reload();
    await has(".wc-regions", "불확실성 0.84");
    assert(await p.isHidden("#site-review-queue"));
    assert(await p.isHidden("#site-regions"));
    const regionPostCount = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "영역별 분석 모델");
    assert.equal(requests.length, regionPostCount);
    runs[0].result = {
      ...regionResult,
      learning: {
        ...regionResult.learning,
        regions: { ...regionInfo, review: false, uncertainty: 0.01 },
      },
    };
    await p.reload();
    await has(".wc-regions", "불확실성 0.01");
    assert.equal(await p.locator("#site-review-confirm").count(), 0);
    runs[0].result = focusedResult;
    await p.reload();
    await has(".wc-multi", "영역별 분석 결과가 없습니다.");
    runs.shift();
    await p.reload();
    await has(".wc-focus", "활성 모달 · 설정");
    assert.equal(await p.locator(".wc-regions").count(), 0);
    await p.check("#site-regular");
    assert(await p.isHidden("#site-focus"));
    assert(!(await p.isChecked("#site-focus")));
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], focusRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: {
        ...semanticResult,
        learning: {
          ...semanticResult.learning,
          focus: {
            ...focusInfo,
            modal: false,
            foreground: null,
            background: null,
            reason: "",
            secondary: [],
          },
        },
      },
    });
    await p.reload();
    await has(".wc-focus", "활성 모달 없음");
    assert.equal(await p.locator(".wc-focus details").count(), 0);
    runs.shift();
    focusReady = false;
    await p.reload();
    await has(".wc-focus", "활성 모달 · 설정");
    assert(await p.isHidden("#site-focus"));
    const focusPostCount = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "모달 분리·대조 학습 모델");
    assert.equal(requests.length, focusPostCount);
    Object.assign(runs[0], { result: semanticResult });
    await p.reload();
    await has(".wc-multi", "모달 분리·대조 학습 결과가 없습니다.");
    runs.shift();
    await p.reload();
    await has(".wc-semantic", "대시보드");
    assert.equal(await p.locator(".wc-focus").count(), 0);
    await p.uncheck("#site-semantic");
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.deepEqual(requests.at(-1)[1], semanticRequest);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: { ...result, warning: "기본 모델로 분류했습니다." },
    });
    await p.reload();
    await has(".wc-multi", "이미지·텍스트 비교 결과가 없습니다");
    await has("#site-out", "기본 모델로 분류했습니다");
    assert.equal(await p.locator(".wc-semantic").count(), 0);
    runs.shift();
    semanticReady = false;
    await p.reload();
    await has(".wc-semantic", "대시보드");
    assert.ok(await p.isHidden("#site-semantic"));
    const postCount = requests.length;
    await p.click("#site-rerun");
    await has("#site-notice", "이미지·텍스트 비교 모델");
    assert.equal(requests.length, postCount);
    runs.shift();
    await p.reload();
    await has("#site-history-button", "SigLIP");
    assert.equal(await p.locator(".wc-semantic").count(), 0);
    await p.uncheck("#site-ai");
    assert.ok(await p.isHidden("#site-siglip"));
    await p.click("#site-rerun");
    await p.waitForSelector("#site-cancel");
    assert.ok(requests.at(-1)[1].siglip && requests.at(-1)[1].multiLabel);
    Object.assign(runs[0], {
      status: "done",
      stage: "완료",
      result: sigResult,
    });
    siglipReady = false;
    await p.reload();
    await p.click("#site-rerun");
    await has("#site-notice", "SigLIP");
    assert.ok(await p.isHidden("#site-siglip"));
    runs.splice(0, 2);
    multiReady = false;
    siglipReady = true;
    await p.reload();
    await has(".wc-additional", "없음");
    await p.click("#site-rerun");
    await has("#site-notice", "다중 유형 모델");
    await p.check("#site-multi");
    await has("#site-multi-info", "SigLIP");
    await p.uncheck("#site-learned-only");
    await p.click("#site-run");
    await p.waitForSelector("#site-cancel");
    assert.ok(requests.at(-1)[1].siglip && requests.at(-1)[1].multiLabel);
    assert.ok(!requests.at(-1)[1].learnedOnly);
    runs.shift();
    siglipReady = false;
    await p.reload();
    await has(".wc-additional", "없음");
    await p.click("#site-rerun");
    await has("#site-notice", "다중 유형 모델");
    runs.splice(0, 2);
    learningReady = false;
    await p.reload();
    await p.click("#site-rerun");
    await has("#site-notice", "학습 모델을 사용할 수 없습니다");
    await has("#site-notice", "./setup.sh");
    assert.ok(await p.isHidden("#site-learned-only"));
    Object.assign(runs[0], {
      device: "mobile",
      full: false,
      learnedOnly: false,
      verifyAI: false,
      useAI: false,
      result: {
        ...result,
        lighthouse: null,
        category: null,
        issues: [],
        assertion: null,
        timings: { browser: 510, dom: 26, keyboard: 350, lighthouse: 0, ai: 0 },
      },
    });
    await p.reload();
    await has("#site-out", "390 × 844");
    assert.equal(await p.locator(".wc-cross").count(), 0);
    assert.equal(await p.locator(".wc-learning").count(), 0);
    assert.equal(await p.locator("#site-correct").count(), 0);
    await has("#site-detail", "보고된 항목이 없습니다");
    await resize(320);
    await p.click(".wc-times summary");
    assert.doesNotMatch(await text(".wc-times"), /Lighthouse|Qwen/);
    await p.click("#site-tab-lighthouse");
    await has("#site-detail", "기본 검사");
    assert.deepEqual(errors, []);
    console.log(
      "Framepick web checks: navigation, local opt-in, queue, cancel, delete, history, compare, export, optional AI import, learned classification, correction, Optuna tuning, class weights, MLflow validation outcomes and retraining, multi-label, SigLIP, modal separation, regions, modal intent, UI objects, modal transitions, offline interactions, review queue, confirmation and undo, image neighbors and cross-check, HTTP warnings, accessibility and responsive layout passed.",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
