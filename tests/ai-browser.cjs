// Run with Node + Playwright. Serve static UI via Playwright route interception.
// No user database, inference engine or live server is involved.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const path = require("node:path");
const fs = require("node:fs/promises");
const web = path.join(__dirname, "../web");
const origin = "http://127.0.0.1:4699";
const categories = ["대시보드", "목록", "설정", "도구"];
const item = {
  id: 1,
  width: 1080,
  height: 720,
  category: "목록",
  title: "목록 화면",
  tags: [],
  colors: [],
  verified: 0,
  platform: "웹",
  theme: "다크",
  notes: "제외될 메모",
  boards: [],
  similar: [],
  report: { evidence: [], suggestions: [], regions: [] },
};
const response = {
  category: "대시보드",
  purpose: "변화한 항목을 구분합니다.",
  cue: "지표와 숫자 <b>원문</b>",
  model_category: "목록",
  basis: "가로로 정렬된 여러 측정값",
  design: {
    title: "기간별 변화",
    cta: "측정값 비교",
    sections: [
      { kind: "list", title: "지난 기록", items: ["지난달", "이번 달"] },
      { kind: "actions", title: "실행", items: ["기록 열기", "비교하기"] },
    ],
  },
  flow: "기간 설정 → 항목 선택",
  tags: ["차트", "필터"],
  layout: "상단에 검색창이 있습니다.",
  findings: [
    {
      area: "필터",
      problem: "버튼 높이가 다릅니다.",
      evidence: "<img src=x onerror=alert(1)>",
      fix: "필터 높이를 맞추세요.",
      check: "키보드로 이동하세요.",
    },
  ],
};
const rechecked = {
  ...response,
  model_category: null,
  basis: null,
  layout: "보류한 제안대로 버튼 사이의 간격을 넓히세요.",
  design: { ...response.design, title: "보류한 시안" },
  findings: [],
  held_hypothesis: "제목과 버튼을 혼동할까요? <img src=x>",
  verification: {
    initial_category: "목록",
    original_purpose: "처음 <b>목적</b>",
    original_cue: "처음 <img src=x onerror=alert(1)>",
    finding: "근거 부족",
    elapsed_ms: 4200,
  },
};
const repaired = {
  ...response,
  model_category: null,
  basis: null,
  triage: { reasons: ["설명과 분류가 어긋납니다. <svg>"] },
  verification: {
    initial_category: "목록",
    original_problem: "수정 전 가설 <img src=x>",
    original_fix: "수정 전 대안 <b>첫 제안</b>",
    finding: "수정",
    elapsed_ms: 3500,
  },
};
(async () => {
  const browser = await chromium.launch();
  try {
    const p = await browser.newPage({
      permissions: ["clipboard-read", "clipboard-write"],
      viewport: { width: 1370, height: 860 },
      locale: "ko-KR",
      reducedMotion: "reduce",
    });
    const errors = [],
      requests = [],
      jobs = [];
    let polls = 0,
      promptVersion = "1",
      ready = true,
      model = "Qwen3-VL-4B-Instruct · Q4_K_M",
      autoResult = repaired,
      verifiedResult = rechecked,
      hold = true;
    p.setDefaultTimeout(4500);
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("dialog", (d) => {
      errors.push(d.message());
      return d.dismiss();
    });
    await p.route("**/*", async (route) => {
      const r = route.request(),
        url = new URL(r.url()),
        u = url.pathname;
      assert.equal(url.origin, origin);
      const reply = (json) => route.fulfill({ json });
      if (u === "/api/library")
        return reply({
          categories,
          boards: [],
          items: [item],
          colors: [],
          feedback: [],
        });
      if (u === "/api/screens/1") return reply(item);
      if (u.startsWith("/media/"))
        return route.fulfill({ path: path.join(web, "logo.svg") });
      if (u === "/api/ai/report") {
        const summary = {
          screens: 1,
          reviewed: 0,
          correct: 0,
          votes: 0,
          helpful: 0,
          median_ms: 12500,
          input_tokens: 1200,
          output_tokens: 300,
        };
        return reply({
          overview: summary,
          usability: summary,
          paired: { screens: 1, overview: summary, usability: summary },
          disagreements: [
            { screen: 1, overview: "대시보드", usability: "목록" },
          ],
        });
      }
      if (u.startsWith("/api/ai/")) {
        if (r.method() === "POST") {
          assert.equal(r.headers()["x-framepick"], "local");
          const body = r.postDataJSON();
          requests.push([u, body]);
          if (u.endsWith("/screens/1")) {
            const prior = jobs.find(
              (j) =>
                j.status === "done" &&
                j.prompt_version === promptVersion &&
                j.model === model &&
                j.variant === body.variant &&
                (j.automatic ? "auto" : !!j.verified) === body.verify &&
                j.focus === body.focus,
            );
            if (prior && !body.force) return reply(prior);
            const job = {
              id: jobs.length + 1,
              screen: 1,
              status: "queued",
              feedback_revision: 0,
              result: null,
              created: new Date().toISOString(),
              model,
              prompt_version: promptVersion,
              variant: body.variant,
              focus: body.focus,
              // Existing records can lack this flag.
              ...(body.verify === "auto"
                ? { automatic: true, verified: false }
                : body.verify
                  ? { verified: true }
                  : {}),
            };
            jobs.unshift(job);
            return reply(job);
          }
          const job = jobs.find((x) => u.includes("/jobs/" + x.id + "/"));
          if (u.endsWith("/cancel")) job.status = "canceled";
          else if (u.endsWith("/feedback")) {
            const { revision, ...fields } = body;
            if (revision !== job.feedback_revision)
              return route.fulfill({
                status: 409,
                json: { detail: "다른 창에서 변경한 피드백입니다." },
              });
            job.feedback = fields;
            job.feedback_revision++;
          } else throw Error(u);
          return reply(job);
        }
        if (u.endsWith("/screens/1")) {
          const recent = jobs.slice(0, 20);
          return reply({
            engine: {
              ready,
              model,
              message: ready ? "" : "모델을 설치하세요.",
            },
            jobs: recent,
            current_job_ids: recent
              .filter(
                (j) => j.prompt_version === promptVersion && j.model === model,
              )
              .map((j) => j.id),
          });
        }
        if (u.startsWith("/api/ai/jobs/")) {
          let job = jobs.find((x) => u.endsWith("/" + x.id));
          polls++;
          if (job.status === "queued") job.status = "running";
          else if (job.status === "running" && !hold) {
            if (job.automatic) job.verified = !!autoResult.verification;
            Object.assign(job, {
              status: "done",
              result: job.automatic
                ? autoResult
                : job.verified
                  ? verifiedResult
                  : response,
              elapsed_ms: job.verified ? 14652 : 10452,
              input_tokens: 485,
              output_tokens: 389,
            });
          }
          return reply(job);
        }
      }
      const file = u === "/" ? "index.html" : u.slice(1);
      assert.match(file, /^[\w.-]+$/);
      return route.fulfill({ path: path.join(web, file) });
    });
    await p.goto(origin + "/?screen=1");
    const ai = () => p.click('[data-do="tab:ai"]');
    await ai();
    assert.ok(await p.isChecked("#ai-once"));
    await p.check("#ai-auto");
    assert.match(await p.innerText("#ai-verify-help"), /불확실/);
    await p.check("#ai-once");
    assert.equal(await p.isChecked("#ai-verify"), false);
    await p.fill("#ai-focus", "검색하기 쉬운가요?");
    await p.click('[data-do="tab:analysis"]');
    await ai();
    assert.equal(await p.inputValue("#ai-focus"), "검색하기 쉬운가요?");
    assert.ok(await p.isChecked("#ai-once"));
    const queuedRead = p.waitForRequest(
      (r) => new URL(r.url()).pathname === "/api/ai/jobs/1",
    );
    await p.click("#ai-start");
    assert.equal(new URL((await queuedRead).url()).search, "");
    const runningRead = await p.waitForRequest(
      (r) => new URL(r.url()).pathname === "/api/ai/jobs/1",
    );
    const wait = Number(new URL(runningRead.url()).searchParams.get("wait_ms"));
    assert.ok(wait > 0 && wait <= 2000);
    await p.click("#ai-cancel");
    await p.waitForSelector("#ai-start");
    assert.equal(requests.length, 2);
    assert.equal(requests[0][1].verify, false);
    hold = false;
    await p.check("[name=ai-variant][value=usability]");
    await p.click("#ai-start");
    await p.waitForSelector("#ai-feedback", {
      state: "attached",
      timeout: 12000,
    });
    assert.equal(jobs[0].variant, "usability");
    assert.equal(jobs[0].focus, "검색하기 쉬운가요?");
    const layout = async (labels) => {
      for (const width of [320, 390, 741, 920, 1320]) {
        await p.setViewportSize({ width, height: 814 });
        const diff = await p.evaluate(() =>
          ["#viewer", "#tabs", "#panel", ".ai-review"].filter((s) => {
            let el = document.querySelector(s);
            return el.scrollWidth > el.clientWidth + 1;
          }),
        );
        assert.deepEqual(diff, [], labels + " overflow at " + width);
      }
    };
    await layout("result");
    await p.click(".ai-basis summary");
    assert.match(await p.innerText(".ai-basis"), /목록/);
    assert.match(await p.innerText(".ai-basis"), /<b>원문<\/b>/);
    assert.equal(await p.locator(".ai-basis b").count(), 0);
    await layout("visible evidence");
    await p.click(".ai-basis summary");
    await p.click("#ai-feedback summary");
    await layout("expanded feedback");
    await p.click("#ai-category-button");
    await p.getByRole("option", { name: "설정" }).click();
    await p.click("[data-ai-vote=yes]");
    await p.fill("#ai-note", "체크");
    await p.click("#ai-save");
    await p.waitForFunction(() =>
      document.querySelector("#ai-save").textContent.includes("완료"),
    );
    assert.deepEqual(jobs[0].feedback, {
      category: "설정",
      helpful: true,
      note: "체크",
    });
    await p.click("#ai-preview");
    await p.waitForSelector("#modal iframe");
    assert.ok(
      (await p.getAttribute("#modal iframe", "srcdoc")).includes(
        response.design.title,
      ),
    );
    await p.keyboard.press("Escape");
    await p.click("#ai-brief");
    await p.click("#ai-copy");
    await p.waitForFunction(() =>
      document.querySelector("#toast")?.innerText.includes("복사"),
    );
    const copied = await p.evaluate(() => navigator.clipboard.readText());
    assert.ok(
      copied.includes(response.findings[0].fix) && !copied.includes(item.notes),
    );
    await p.keyboard.press("Escape");
    async function downloadReview() {
      const download = p.waitForEvent("download");
      await p.click("#ai-json");
      return JSON.parse(
        await fs.readFile(await (await download).path(), "utf8"),
      );
    }
    const obj = await downloadReview();
    assert.equal(obj.result.category, "대시보드");
    assert.equal(obj.result.layout, response.layout);
    assert.deepEqual(obj.result.design, response.design);
    jobs[0].feedback_revision++;
    jobs[0].feedback.note = "다른 값";
    await p.fill("#ai-note", "다음 검토 초점");
    await p.click("#ai-save");
    await p.waitForFunction(() =>
      document.querySelector("#ai-save").innerText.includes("다시 저장"),
    );
    assert.ok(
      (await p.innerText("#ai-feedback [role=alert]")).includes("다른 값"),
    );
    assert.equal(await p.inputValue("#ai-note"), "다음 검토 초점");
    await p.click("#ai-save");
    await p.waitForFunction(() =>
      document.querySelector("#ai-save").innerText.includes("완료"),
    );
    await p.click("#ai-reuse");
    assert.equal(await p.inputValue("#ai-focus"), "다음 검토 초점");
    assert.equal(jobs.length, 2);
    await p.click("#ai-back");
    await p.click("#ai-config");
    await p.check("[name=ai-variant][value=overview]");
    await p.click("#ai-start");
    await p.waitForSelector("#ai-compare", { timeout: 10000 });
    await p.click("#ai-config");
    await p.click("#ai-cached");
    assert.equal(jobs.length, 3);
    await layout("history");
    await p.click("#ai-compare");
    await p.waitForSelector("#modal .ai-pair");
    assert.equal(await p.locator("#modal .vl-evidence").count(), 0);
    assert.equal(await p.locator("#viewer .vl-evidence").count(), 1);
    await p.setViewportSize({ width: 320, height: 720 });
    assert.ok(
      await p
        .locator("#modal")
        .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    );
    await p.keyboard.press("Escape");
    promptVersion = "2";
    // The matching job is older than the 20 rows returned by history.
    const previous = jobs[0];
    jobs.unshift({ ...previous, id: 4, prompt_version: promptVersion });
    for (let id = 5; id <= 24; id++) jobs.unshift({ ...previous, id });
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.click("#ai-config");
    assert.ok(await p.isHidden("#ai-cached"));
    assert.equal(await p.innerText("#ai-start"), "분석 시작");
    await p.click("#ai-back");
    await p.waitForSelector("#ai-compare");
    await p.click("#ai-config");
    await p.click("#ai-start");
    await p.waitForSelector("#ai-compare");
    assert.equal(requests.at(-1)[1].force, false);
    assert.equal(jobs.length, 24);
    assert.equal(await p.inputValue("#ai-history"), "4");
    await p.click("#ai-config");
    assert.match(await p.innerText("#ai-cached"), /#4$/);
    await p.click("#ai-start");
    await p.waitForSelector("#ai-compare", { timeout: 10000 });
    assert.equal(requests.at(-1)[1].force, true);
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.click("#ai-config");
    assert.match(await p.innerText("#ai-cached"), /#25$/);
    await p.click("#ai-cached");
    ready = false;
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.waitForSelector("#ai-brief");
    await p.click("#ai-config");
    await p.getByText("모델을 설치하세요.", { exact: true }).waitFor();
    await p.click("#ai-back");
    await p.waitForSelector("#ai-feedback", { state: "attached" });
    // A taxonomy name alone is not a useful purpose or development brief.
    jobs[0].result = {
      ...jobs[0].result,
      category: "편집",
      scope: "입력 양식",
      model_category: undefined,
      basis: undefined,
      purpose: "편집을 한다",
      cue: "본문에 항목을 나란히 배치",
    };
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.waitForSelector(".ai-purpose");
    assert.match(await p.innerText(".ai-purpose"), /본문에 항목을 나란히 배치/);
    assert.match(await p.textContent(".ai-basis"), /입력 양식/);
    await p.click("#ai-brief");
    assert.match(await p.inputValue("#ai-prompt"), /화면 단서  본문에 항목/);
    assert.match(await p.inputValue("#ai-prompt"), /입력 양식/);
    await p.keyboard.press("Escape");
    jobs[0].review_candidate = "설정";
    await p.setViewportSize({ width: 1250, height: 880 });
    await p.click('[data-do="close"]');
    await p.click("[data-page=report]");
    await p.click(".ai-disagreements summary");
    assert.match(await p.innerText(".ai-disagreements button"), /대시보드/);
    await p.setViewportSize({ width: 360, height: 812 });
    assert.ok(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
    );
    await p.click('.ai-disagreements [data-do="ai-view:1"]');
    await p.waitForSelector("#ai-config");
    assert.match(await p.innerText(".ai-basis summary"), /유형 확인 필요/);
    await p.click("#ai-review-type");
    assert.equal(
      await p.evaluate(() => document.activeElement.id),
      "ai-category-button",
    );
    ready = true;
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.click("#ai-config");
    assert.match(await p.innerText("#ai-cached"), /#25$/);
    await p.getByRole("radio", { name: "항상 재검토", exact: true }).check();
    assert.ok(await p.isHidden("#ai-cached"));
    await layout("verification option");
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.click("#ai-config");
    assert.ok(await p.isChecked("#ai-verify"));
    hold = true;
    await p.click("#ai-start");
    await p.waitForSelector("#ai-cancel");
    assert.match(await p.innerText(".ai-review"), /재검토/);
    assert.equal(requests.at(-1)[1].verify, true);
    assert.equal(requests.at(-1)[1].force, false);
    hold = false;
    await p.waitForSelector(".ai-verification", { timeout: 10000 });
    const detail = await p.innerText(".ai-verification");
    assert.match(detail, /목록.*대시보드/);
    assert.match(detail, /처음 <b>목적<\/b>/);
    assert.ok(
      detail.includes(response.purpose) && detail.includes(response.cue),
    );
    assert.equal(await p.locator(".ai-verification img").count(), 0);
    assert.match(detail, /4\.2초/);
    assert.match(await p.innerText(".ai-info summary"), /총 14\.7초/);
    assert.match(
      await p.innerText(".ai-message:has-text('보류')"),
      /보류.*근거 부족/,
    );
    assert.ok(await p.isDisabled("#ai-brief"));
    assert.ok(await p.isDisabled("#ai-preview"));
    assert.equal(await p.locator(".ai-layout").count(), 0);
    assert.ok(!(await p.textContent(".ai-review")).includes(rechecked.layout));
    await p.click(".ai-held summary");
    assert.ok(
      (await p.innerText(".ai-held")).includes(rechecked.held_hypothesis),
    );
    assert.equal(await p.locator(".ai-held img").count(), 0);
    assert.match(await p.innerText("#ai-history-button"), /재검토/);
    await layout("verified result");
    await p.click("#ai-compare");
    assert.match(await p.innerText("#ai-current"), /처음 <b>목적<\/b>/);
    assert.ok(!(await p.textContent("#ai-current")).includes(rechecked.layout));
    assert.ok(
      (await p.textContent("#ai-alternative")).includes(response.layout),
    );
    assert.doesNotMatch(await p.innerText("#ai-other-button"), /재검토/);
    assert.equal(
      await p.locator("#ai-alternative .ai-verification").count(),
      0,
    );
    await p.setViewportSize({ width: 320, height: 720 });
    assert.ok(
      await p
        .locator("#modal")
        .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    );
    await p.keyboard.press("Escape");
    await p.click("#ai-config");
    assert.ok(await p.isChecked("#ai-verify"));
    assert.match(await p.innerText("#ai-cached"), /#26$/);
    await p.check("#ai-once");
    assert.match(await p.innerText("#ai-cached"), /#25$/);
    await p.check("#ai-verify");
    assert.match(await p.innerText("#ai-cached"), /#26$/);
    verifiedResult = {
      ...response,
      verification: {
        initial_category: response.category,
        finding: "유지",
        elapsed_ms: 4200,
      },
    };
    await p.click("#ai-start");
    await p.waitForSelector(".ai-verification", { timeout: 10000 });
    assert.equal(requests.at(-1)[1].verify, true);
    assert.equal(requests.at(-1)[1].force, true);
    assert.match(await p.innerText(".ai-verification"), /대시보드.*유지/);
    assert.ok(await p.isEnabled("#ai-brief"));
    assert.ok(await p.isEnabled("#ai-preview"));
    assert.ok((await p.textContent(".ai-layout")).includes(response.layout));
    await p.click("#ai-feedback summary");
    await p.fill("#ai-note", "이 부분도 검토해 주세요.");
    await p.click("#ai-reuse");
    assert.ok(await p.isChecked("#ai-verify"));
    // An ordinary review with the other perspective must not trigger a
    // disagreement with a rechecked review, even when the focus is the same.
    jobs.find((j) => j.id === 25).variant = "usability";
    // Old records can still contain the rejected suggestion and its design.
    jobs.find((j) => j.id === 26).result = {
      ...rechecked,
      findings: response.findings,
      matched_tabs: true,
    };
    await p.click('[data-do="tab:analysis"]');
    await ai();
    assert.doesNotMatch(await p.innerText(".ai-basis summary"), /관점별/);
    await p.click("#ai-compare");
    assert.equal(await p.inputValue("#ai-other"), "26");
    assert.ok(
      !(await p.textContent("#ai-alternative")).includes(rechecked.layout),
    );
    assert.ok(
      !(await p.textContent("#ai-alternative")).includes(
        response.findings[0].fix,
      ),
    );
    await p.keyboard.press("Escape");
    await p.click("#ai-history-button");
    await p.getByRole("option", { name: /^#26 / }).click();
    assert.ok(await p.isDisabled("#ai-brief"));
    assert.ok(await p.isDisabled("#ai-preview"));
    assert.equal(await p.locator(".ai-layout").count(), 0);
    const held = (await downloadReview()).result;
    assert.equal(held.held_hypothesis, undefined);
    assert.equal(held.verification.finding, "근거 부족");
    assert.equal(held.layout, undefined);
    assert.equal(held.design, undefined);
    assert.deepEqual(held.findings, []);
    assert.equal(held.matched_tabs, undefined);
    // No initial proposal is distinct from a rejected proposal.
    jobs[0].result = {
      ...verifiedResult,
      findings: [],
      verification: { ...verifiedResult.verification, finding: "해당 없음" },
    };
    await p.click('[data-do="tab:analysis"]');
    await ai();
    assert.ok(await p.isEnabled("#ai-preview"));
    assert.ok(await p.isDisabled("#ai-brief"));
    assert.ok((await p.textContent(".ai-layout")).includes(response.layout));
    // A selective job can finish with or without a second call. Its requested
    // mode stays distinct in both the history and the reuse key.
    await p.click("#ai-config");
    await p.fill("#ai-focus", jobs[0].focus);
    await p.check("#ai-auto");
    assert.ok(await p.isHidden("#ai-cached"));
    await layout("automatic review options");
    await p.click("#ai-start");
    await p.waitForSelector(".ai-revision");
    assert.equal(requests.at(-1)[1].verify, "auto");
    assert.equal(requests.at(-1)[1].force, false);
    assert.match(await p.innerText("#ai-history-button"), /자동 재검토/);
    assert.match(await p.innerText(".ai-verification"), /설명과 분류.*<svg>/);
    await p.click(".ai-revision summary");
    const revisions = await p.innerText(".ai-revision");
    for (const text of [
      repaired.verification.original_problem,
      repaired.verification.original_fix,
      repaired.findings[0].problem,
      repaired.findings[0].fix,
    ])
      assert.ok(revisions.includes(text), text);
    assert.equal(await p.locator(".ai-verification :is(img,svg)").count(), 0);
    await layout("automatic revisions");
    assert(await p.isDisabled("#ai-brief"));
    assert(await p.isDisabled("#ai-preview"));
    const unconfirmed = await downloadReview();
    assert.equal(unconfirmed.result.design, undefined);
    assert.equal(unconfirmed.result.layout, undefined);
    assert.deepEqual(unconfirmed.result.findings, []);
    assert.equal(unconfirmed.revision_included, false);
    await p.check("#ai-include-revision");
    assert(await p.isEnabled("#ai-brief"));
    assert(await p.isEnabled("#ai-preview"));
    await p.uncheck("#ai-include-revision");
    assert(await p.isDisabled("#ai-preview"));
    await p.check("#ai-include-revision");
    const fixedJob = await downloadReview();
    assert.ok(fixedJob.automatic && fixedJob.verified);
    assert.equal(fixedJob.result.verification.finding, "수정");
    assert.doesNotMatch(JSON.stringify(fixedJob), /수정 전/);
    assert.deepEqual(fixedJob.result.findings, repaired.findings);
    assert.equal(fixedJob.result.layout, repaired.layout);
    await p.click("#ai-brief");
    assert.doesNotMatch(await p.inputValue("#ai-prompt"), /수정 전/);
    assert.ok(
      (await p.inputValue("#ai-prompt")).includes(repaired.findings[0].fix),
    );
    await p.keyboard.press("Escape");
    await p.click("#ai-preview");
    await p.waitForSelector("#modal iframe");
    const design = await p.getAttribute("#modal iframe", "srcdoc");
    assert.doesNotMatch(design, /수정 전/);
    assert.ok(design.includes(repaired.design.title));
    await p.keyboard.press("Escape");
    await p.click("#ai-config");
    assert.ok(await p.isChecked("#ai-auto"));
    assert.match(await p.innerText("#ai-cached"), /#28$/);
    await p.check("#ai-verify");
    assert.match(await p.innerText("#ai-cached"), /#27$/);
    await p.check("#ai-auto");
    autoResult = { ...response, triage: { reasons: [] } };
    await p.click("#ai-start");
    await p.waitForSelector(".ai-skipped");
    assert.equal(requests.at(-1)[1].verify, "auto");
    assert.equal(requests.at(-1)[1].force, true);
    assert.match(await p.innerText(".ai-skipped"), /1회/);
    assert.equal(await p.locator(".ai-verification").count(), 0);
    assert.match(await p.innerText("#ai-history-button"), /자동 1회/);
    await p.click("#ai-compare");
    assert.match(await p.innerText("#ai-current"), /1회/);
    assert.equal(await p.inputValue("#ai-other"), "28");
    assert.ok(
      (await p.textContent("#ai-alternative")).includes(
        repaired.verification.original_fix,
      ),
    );
    await p.keyboard.press("Escape");
    await p.click("#ai-config");
    assert.ok(await p.isChecked("#ai-auto"));
    assert.match(await p.innerText("#ai-cached"), /#29$/);
    await p.check("#ai-once");
    assert.ok(await p.isHidden("#ai-cached"));
    await p.check("#ai-auto");
    await p.click("#ai-back");
    // A suppressed repair must not expose a proposal or design from an earlier step.
    const priorResult = jobs[0].result;
    jobs[0].result = { ...repaired, findings: [] };
    await p.click('[data-do="tab:analysis"]');
    await ai();
    assert.ok(await p.isDisabled("#ai-brief"));
    assert.ok(await p.isDisabled("#ai-preview"));
    const suppressed = await downloadReview();
    assert.equal(suppressed.result.layout, undefined);
    assert.equal(suppressed.result.design, undefined);
    jobs[0].result = priorResult;
    // Reopening such a record under 8B must not send an unsupported mode.
    model = "Qwen3-VL-8B-Instruct · Q4_K_M";
    await p.click('[data-do="tab:analysis"]');
    await ai();
    await p.click("#ai-config");
    assert.equal(await p.locator("#ai-auto").count(), 0);
    assert.ok(await p.isChecked("#ai-once"));
    assert.ok(await p.isHidden("#ai-cached"));
    await p.click("#ai-start");
    await p.waitForSelector("#ai-feedback");
    assert.equal(requests.at(-1)[1].verify, false);
    assert.deepEqual(errors, []);
    assert.ok(polls >= 2);
    console.log(
      "Qwen panel, cancellation, draft, feedback, export, comparison, automatic/forced review, revised proposals, 320–1320px: OK",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
