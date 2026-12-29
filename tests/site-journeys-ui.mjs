import { chromium } from "playwright";
import assert from "node:assert/strict";
import test from "node:test";

const sample = () => {
  const base = {
    id: "observed",
    status: "complete",
    mode: "benchmark",
    title: "두 프로젝트",
    created: "2026-12-27T19:00:00Z",
  };
  const step = (i) => ({
    label: i ? "메뉴 열기" : "시작 화면",
    image: "/api/journeys/observed/images/00" + i + ".jpg",
    focus: "BUTTON",
    dialogs: i,
  });
  const result = {
    reached: true,
    defect: true,
    ms: 2900,
    reason: "판정 <b>데이터</b>",
  };
  const stats = {
    tp: 1,
    fp: 0,
    tn: 1,
    fn: 0,
    count: 2,
    reached: 2,
    unresolved: 0,
    positives: 1,
    negatives: 1,
    total_ms: 5800,
    recall: 100,
    fpr: 0,
    evaluated_fpr: 0,
  };
  const report = {
    ...base,
    mlflow: "http://127.0.0.1:4807/#/experiments/4/runs/abc",
    summary: {
      agent: stats,
      guided: stats,
      single: {
        ...stats,
        tp: 0,
        tn: 0,
        fn: 1,
        reached: 0,
        recall: 0,
        unresolved: 2,
        evaluated_fpr: null,
        fpr: 0,
      },
    },
    cases: [true, false].map((truth, i) => ({
      id: i ? "002" : "001",
      title: "창을 열기",
      project: "Project <tag>",
      goal: "Show menu",
      source: i
        ? "javascript:alert()"
        : "https://github.com/user/repo/commit/abc",
      version: "abcdef123456",
      build: i ? "after" : "before",
      truth,
      evidence: "관측 " + i,
      agent: { ...result, defect: truth, steps: [step(0), step(1)] },
      guided: result,
      single: { ...result, defect: null, reached: false },
    })),
  };
  return report;
};

async function setup(t, start) {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 320, height: 740 } });
  page.setDefaultTimeout(3500);
  const errors = [],
    requests = [],
    runs = start ? [start] : [];
  page.on("pageerror", (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  await page.route("**/*", async (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      path = url.pathname;
    if (url.host !== "127.0.0.1:4699") {
      errors.push(req.url());
      return route.abort();
    }
    if (path === "/api/journeys" && req.method() === "POST") {
      requests.push(req.postDataJSON());
      assert.equal(req.headers()["x-framepick"], "local");
      runs.unshift({
        id: "local",
        mode: "custom",
        title: "trial",
        status: "complete",
        created: new Date().toISOString(),
        summary: null,
        cases: [
          {
            id: "001",
            title: "trial",
            goal: "메뉴 열기",
            truth: null,
            agent: {
              defect: null,
              reached: false,
              ms: 1500,
              reason: "실패",
              steps: [],
            },
          },
        ],
      });
      return route.fulfill({ json: { id: "local" } });
    }
    if (path === "/api/journeys")
      return route.fulfill({ json: { runs, active: null, ready: true } });
    const idx = runs.findIndex((r) => path === "/api/journeys/" + r.id);
    if (idx >= 0) {
      if (req.method() === "DELETE") {
        runs.splice(idx, 1);
        return route.fulfill({ json: { ok: true } });
      }
      return route.fulfill({ json: runs[idx] });
    }
    if (path.endsWith(".jpg"))
      return route.fulfill({
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"></svg>',
      });
    if (
      /^\/(?:journeys\.(html|js|css)|qa\.css|style\.css|choices\.js|line\.svg|logo\.svg|.*\.woff2)$/.test(
        path,
      )
    )
      return route.fulfill({
        path: new URL("../web" + path, import.meta.url).pathname,
      });
    return route.fulfill({ status: 404 });
  });
  await page.goto(
    "http://127.0.0.1:4699/journeys.html" +
      (start ? "?run=observed&case=002" : ""),
  );
  return { page, requests };
}

test("multi-screen report separates unreachable targets and enables step review", async (t) => {
  const { page } = await setup(t, sample());
  await page.waitForSelector("#inspection [data-step]");
  assert.equal(
    await page
      .locator("[data-row][aria-current=true]")
      .getAttribute("data-row"),
    "1",
  );
  assert.match(
    await page.locator('#scores [data-method="single"]').innerText(),
    /산출 불가/,
  );
  assert.match(await page.locator("#inspection").innerText(), /미도달/);
  assert.equal(
    await page
      .locator("#inspection tag, #inspection a[href^='javascript:']")
      .count(),
    0,
  );
  await page.click('[data-row="0"]');
  assert.equal(new URL(page.url()).searchParams.get("case"), "001");
  assert.match(
    await page.locator("#inspection a").first().getAttribute("href"),
    /^https:\/\/github.com/,
  );
  await page.click('[data-step="1"]');
  assert.match(await page.locator("#frame").getAttribute("src"), /001.jpg$/);
  await page.click("#frame");
  await page.keyboard.press("ArrowLeft");
  assert.match(
    await page.locator("#photo img").getAttribute("src"),
    /000.jpg$/,
  );
  await page.keyboard.press("Escape");
  for (const width of [320, 390, 800, 1365]) {
    await page.setViewportSize({ width, height: 750 });
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      ),
      0,
    );
  }
});

test("custom journey start and delete, non-HTML goal and no reference scores", async (t) => {
  const { page, requests } = await setup(t, null);
  await page.click("#new-run");
  await page.check("#planned");
  await page.fill("#url", "https://example.com/");
  await page.fill("#goal", "메뉴 열기");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#form .form-error");
  assert.equal(requests.length, 0);
  await page.fill("#url", "http://localhost:3000/");
  await page.fill("#goal", "메뉴 열기");
  await page.check('[name="viewport"][value=desktop]');
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#inspection");
  assert.deepEqual(requests, [
    { url: "http://localhost:3000/", goal: "메뉴 열기", viewport: "desktop" },
  ]);
  assert.equal(await page.isVisible("#scores"), false);
  assert.match(await page.locator("#inspection").innerText(), /미도달/);
  await page.click("#remove");
  await page.click('#confirm button[type="submit"]');
  await page.waitForSelector("#notice");
  assert.equal(await page.isVisible("#inspection"), false);
});

test("polls a running journey and preserves unresolved alerts as inconclusive", async (t) => {
  const run = sample();
  run.status = "running";
  run.done = 1;
  run.total = 3;
  run.phase = "탐색 중";
  const { page } = await setup(t, run);
  await page.waitForSelector("#progress-panel");
  assert.equal(await page.isDisabled("#new-run"), true);
  run.cases[1].agent.reached = false;
  run.cases[1].agent.defect = false;
  run.status = "complete";
  await page.waitForSelector("#inspection", { timeout: 5000 });
  assert.equal(
    await page.locator("#inspection .outcome").first().innerText(),
    "미도달",
  );
  await page.click('[data-filter="2"]');
  assert.equal(await page.locator("[data-row]").count(), 1);
  assert.equal(await page.locator("#mlflow").getAttribute("href"), run.mlflow);
});

test('URL-only discovery and verified regression test access',async t=>{
 const run=sample()
 run.discovery=true
 run.summary={previous:run.summary.single,agent:{...run.summary.agent,generated:1,verified:1,reproduced:1}}
 run.cases[0].regression={file:'001-regression.mjs',verified:true,before:{status:'red'},after:{status:'green'},source:{status:'red'}}
 const {page,requests}=await setup(t,run)
 await page.waitForSelector('#inspection')
 await page.click('[data-row="0"]')
 assert.match(await page.locator('#scores').innerText(),/자동 발견/)
 assert.equal(await page.locator('#inspection .route-note').count(),0)
 assert.match(await page.locator('#inspection .test-link').getAttribute('href'),/tests\/001-regression.mjs$/)
 await page.click('#new-run')
 await page.check('#discover')
 await page.fill('#url','http://localhost:3000/')
 await page.click('#form button[type="submit"]')
 await page.waitForSelector('#inspection')
 assert.equal(requests[0].discover,true)
})

test("an off-route red-to-green pair is never counted as a confirmed regression", async (t) => {
  const run = sample();
  run.discovery = true;
  run.summary = { previous: run.summary.single, agent: {
    ...run.summary.agent, generated: 1, verified: 0, reproduced: 1,
    alerts: 1, off_route_alerts: 1, off_route_fp: 1, fpr: 100, fp: 1,
  }};
  Object.assign(run.cases[1].agent, {reached: false, raw: true, defect: null});
  run.cases[1].regression = {
    file: "002-regression.mjs", verified: false,
    before: {status:"red"}, after: {status:"green"}, source: {status:"red"},
  };
  const {page} = await setup(t, run);
  await page.waitForSelector(".replay-box");
  assert.match(await page.locator(".replay-box").innerText(), /기준 경로와 달라/);
  assert.equal(await page.locator('[data-filter="5"]').count(), 0);
  assert.equal(await page.locator('[data-filter="6"]').count(), 1);
  assert.match(await page.locator("#scores").innerText(), /경로 밖 경고 1건/);
});

test("blind check shows both regression denominators and explains a withheld alert", async t => {
  const run=sample();
  run.purpose=true;
  run.discovery=true;
  run.summary = {
    previous: {...run.summary.agent, generated:2, verified:1, reproduction_rate:50, end_to_end_ms:16000},
    agent: {...run.summary.agent, generated:1, verified:1, reproduction_rate:100,
      review_ms:690, rejected:1, held:0, suppressed:1, end_to_end_ms:12000}
  };
  run.cases[1].agent={...run.cases[1].agent, reached:false, defect:null, raw:null,
    review:{status:"operation", ms:40, original_alert:true, reason:"링크를 선택해야 합니다. <b>test</b>"}};
  run.cases[0].agent.review={status:"aligned", ms:650, original_alert:true, reason:"일치"};
  const {page}=await setup(t,run);
  await page.waitForSelector("#inspection");
  assert.match(await page.locator('#scores [data-method="previous"]').innerText(),/재현 성공률\s+50%/);
  assert.match(await page.locator('#scores [data-method="agent"]').innerText(),/재현 성공률\s+100%/);
  assert.match(await page.locator("#scores").innerText(),/보류한 경고 1건/);
  assert.match(await page.locator("#inspection").innerText(), /조작 방식 불일치/);
  assert.match(await page.locator("#inspection").innerText(), /<b>test<\/b>/);
  assert.equal(await page.locator(".test-link").count(),0);
  await page.click('[data-filter="7"]');
  assert.equal(await page.locator('[data-row]').count(),1);
  for (const width of [320,390,810,1350]){
    await page.setViewportSize({width,height:800});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  }
});

test("a matching reference that the reviewer discarded is explicitly labeled", async t=>{
  const run=sample()
  run.purpose=true
  run.discovery=true
  run.summary={previous:{...run.summary.single,verified:1,generated:1,reproduction_rate:100},
    agent:{...run.summary.agent,verified:0,generated:0,reproduction_rate:null}}
  Object.assign(run.cases[0].agent,{reached:false,defect:null,review:{
    status:"target",original_alert:true,reason:"대상이 다릅니다.",ms:303}})
  run.cases[0].previous_regression={verified:true}
  const {page}=await setup(t,run)
  await page.click('[data-row="0"]')
  assert.match(await page.locator('.purpose-check').innerText(),/실제 결함.*놓쳤습니다/)
  assert.match(await page.locator('#scores [data-method="agent"]').innerText(),/생성된 테스트 없음/)
  assert.equal(await page.locator('.test-link').count(),0)
})

test("goal review is the automatic default with a deliberate baseline opt-out",async t=>{
  const {page,requests}=await setup(t,null)
  await page.click('#new-run')
  assert.equal(await page.locator('#verify-goal:checked').count(),1)
  await page.check("#planned")
  assert.equal(await page.locator("#verify-goal").isVisible(),false)
  await page.check("#discover")
  await page.uncheck("#verify-goal")
  await page.fill("#url","http://127.0.0.1:3000/")
  await page.click('#form button[type="submit"]')
  await page.waitForSelector('#inspection')
  assert.equal(requests[0].verify_goal,false)
  assert.equal(requests[0].separate,false)
  await page.click('#new-run')
  assert.equal(await page.locator('#verify-goal:checked').count(),1)
})

test("retry controls follow goal verification, reset on a new run and submit only explicit opt-outs", async t => {
  const {page, requests} = await setup(t, null);
  await page.click("#new-run");
  const recovery = page.locator("#recovery");
  assert.equal(await recovery.isChecked(), true);
  assert.equal(await recovery.isVisible(), true);
  await page.check("#planned");
  assert.equal(await recovery.isVisible(), false);
  await page.check("#discover");
  await page.uncheck("#verify-goal");
  assert.equal(await recovery.isVisible(), false);
  await page.check("#verify-goal");
  await recovery.uncheck();
  await page.fill("#url", "http://127.0.0.1:3100/");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#inspection");
  assert.equal(requests[0].recovery, false);
  assert.equal(requests[0].verify_goal, undefined);
  await page.click("#new-run");
  assert.equal(await recovery.isChecked(), true);
  for (const width of [320, 390, 810]) {
    await page.setViewportSize({width,height:730});
    assert(await page.locator("#setup").evaluate(el => el.scrollWidth <= el.clientWidth));
  }
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup", {state:"hidden"});
  assert.equal(requests[1].discover, true);
  assert.equal(requests[1].recovery, undefined);
  assert.equal(requests[1].verify_goal, undefined);
});

test("recovery results distinguish discarded actions, keyboard route and visual evidence", async t => {
  const run = sample();
  const method = {...run.summary.agent, generated:1, verified:1, end_to_end_ms:6700,
    reproduction_rate:100, held:0, review_ms:220, rejected:0, suppressed:0};
  run.recovery = true;
  run.discovery = true;
  run.summary = {
    previous: {...method,unresolved:1,unresolved_rate:50},
    agent: {...method,unresolved_rate:0,retry_count:1,keyboard_count:1,cross_checked:1}
  };
  Object.assign(run.cases[1].agent, {
    review:{status:"aligned",ms:155,reason:"경로가 맞습니다."},
    keyboard:false,
    retries:[{status:"target",labels:["<svg onload=fail()>","단계".repeat(120)],
      reason:"다른 항목을 열었습니다. <b>검사</b>"}],
    visual:{status:"confirmed",reason:"화면에서 메뉴가 닫힌 것을 확인했습니다."}
  });
  Object.assign(run.cases[0].agent, {
    keyboard:true,
    visual:{status:"conflict",reason:"화면에는 창이 남아 있습니다. <b>확인</b>"}
  });
  const {page} = await setup(t,run);
  await page.waitForSelector("#inspection");
  const previous = await page.locator('#scores [data-method="previous"]').innerText();
  const agent = await page.locator('#scores [data-method="agent"]').innerText();
  assert.match(previous,/목적 검증/);
  assert.doesNotMatch(previous,/모델 호출|기존 재탐색/);
  assert.match(previous,/미판정률 50%/);
  assert.match(agent,/재탐색/);
  assert.match(agent,/미판정률 0%/);
  const summary = await page.locator("#scores").innerText();
  assert.match(summary,/재시도 1회/);
  assert.match(summary,/키보드 모드 1건/);
  assert.match(summary,/화면·포커스 근거 확인 1건/);
  assert.doesNotMatch(await page.locator("#inspection").innerText(),/키보드로 탐색/);
  assert.match(await page.locator(".visual-check").innerText(), /메뉴가 닫힌 것/);
  await page.click(".retries summary");
  assert.match(await page.locator(".retries").innerText(),/다른 항목.*<b>검사<\/b>/);
  assert.equal(await page.locator(".retries svg").count(), 0);
  for (const width of [320,390,740,741,810,970,1024,1350]) {
    await page.setViewportSize({width,height:800});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  }
  await page.getByRole("button",{name:/화면 불일치/}).click();
  assert.equal(await page.locator("[data-row]").count(),1);
  assert.match(await page.locator("#inspection").innerText(),/키보드로 탐색/);
  assert.match(await page.locator(".visual-check").innerText(),/불일치/);
  assert.match(await page.locator(".visual-check").innerText(),/<b>확인<\/b>/);
  assert.equal(await page.locator(".retries").count(),0);
  await page.locator("#filters").getByRole("button",{name:/재시도/}).click();
  assert.equal(await page.locator("[data-row]").count(),1);
  assert.match(await page.locator(".visual-check").innerText(),/화면·포커스 근거 확인/);
});

test("local run with insufficient evidence shows the reason even without benchmark scores", async t => {
  const run=sample();
  Object.assign(run,{mode:"custom",recovery:true,verify_goal:true,summary:null});
  Object.assign(run.cases[1].agent,{visual:{status:"insufficient",reason:"전환 중인 화면입니다."}});
  const {page}=await setup(t,run);
  await page.waitForSelector("#inspection");
  assert.equal(await page.locator("#scores").isVisible(),false);
  assert.match(await page.locator("#inspection").innerText(),/전환 중인 화면/);
  assert.match(await page.locator("#scope").innerText(),/재탐색/);
});

test("automatic discovery sends an explicit split decision only when its parent controls allow it", async t => {
  const {page,requests} = await setup(t,null);
  const separate = page.getByRole("checkbox",{name:"동작·의미 분리"});
  await page.click("#new-run");
  assert(await separate.isChecked());
  assert.match(await page.locator("#strategy-help").innerText(),/Playwright.*AI/);
  await page.check("#planned");
  assert(await page.locator("#separate").isDisabled());
  assert(await page.locator("#separate").isHidden());
  await page.check("#discover");
  await page.uncheck("#verify-goal");
  assert(await page.locator("#separate").isHidden());
  await page.check("#verify-goal");
  await page.uncheck("#recovery");
  assert(await page.locator("#separate").isHidden());
  assert(await page.locator("#separate").isDisabled());
  await page.fill("#url","http://127.0.0.1:3110/");
  const submit = async expected => {
    const i = requests.length;
    await page.click('#form button[type="submit"]');
    await page.waitForSelector("#setup",{state:"hidden"});
    assert.equal(requests[i].separate,expected);
  };
  await submit(false);
  await page.click("#new-run");
  await separate.uncheck();
  assert.doesNotMatch(await page.locator("#strategy-help").innerText(),/Playwright/);
  await submit(false);
  await page.click("#new-run");
  assert(await separate.isChecked());
  await submit(true);
});

test("split report compares unresolved tasks, timings and calls and explains evidence once",async t=>{
  const run=sample();
  const stats={...run.summary.agent,unresolved_rate:0,generated:1,verified:1,reproduction_rate:100,
    mean_ms:2900,end_to_end_ms:6750,model_calls:3,browser_only:1};
  run.separate=true;
  run.discovery=true;
  run.recovery=true;
  run.summary={
    previous:{...stats,unresolved_rate:50,unresolved:1,verified:0,reproduction_rate:0,mean_ms:3800,
      end_to_end_ms:8400,model_calls:7,browser_only:0},
    agent:stats
  };
  const reason="포커스 위치를 직접 확인했습니다. <svg onload=fail()>";
  for (const [i,row] of run.cases.entries()){
    const message=i?reason:"이동한 화면의 뜻을 확인했습니다.";
    row.previous={...row.agent,model_calls:i?4:3};
    Object.assign(row.agent,{
      review:{status:"aligned",reason:message,ms:100},
      proof:{mode:i?"browser":"hybrid",reason:message},model_calls:i?0:3
    });
  }
  const {page}=await setup(t,run);
  await page.waitForSelector("#inspection");
  const before=await page.locator('#scores [data-method="previous"]').innerText();
  const after=await page.locator('#scores [data-method="agent"]').innerText();
  for(const [value,expected] of [
    [before,["기존 재탐색","결함 탐지율 100%","오탐률 0%","미판정률 50%","재현 성공률 0%",
      "평균 검증 시간 3.80초","재실행 포함 8.40초","모델 호출 7회","모델 호출 없는 검사 0건"]],
    [after,["Playwright·AI 분리","결함 탐지율 100%","오탐률 0%","미판정률 0%","재현 성공률 100%",
      "평균 검증 시간 2.90초","재실행 포함 6.75초","모델 호출 3회","모델 호출 없는 검사 1건"]],
  ]) for(const label of expected) assert(value.replace(/\s+/g," ").includes(label),label);
  const inspect=page.locator("#inspection");
  assert.equal((await inspect.innerText()).split(reason).length,2);
  assert.equal(await inspect.locator(".purpose-check svg").count(),0);
  assert.match(await inspect.innerText(),/Playwright로 동작 확인/);
  assert.match(await inspect.innerText(),/모델 호출 0회/);
  assert.match(await inspect.innerText(),/모델 호출 4회/);
  await page.click('[data-row="0"]');
  assert.match(await inspect.innerText(),/AI로 의미 확인/);
  for (const width of [320,390,740,741,855,970,1024,1180,1280,1450]) {
    await page.setViewportSize({width,height:740});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
  }
});

test("custom split inspections handle missing proof on errors without claiming browser verification",async t=>{
  const run=sample();
  Object.assign(run,{mode:"custom",separate:true,summary:null});
  Object.assign(run.cases[1].agent,{error:true,reason:"브라우저 연결 실패",reached:false,defect:null});
  const {page}=await setup(t,run);
  await page.waitForSelector("#inspection");
  assert.match(await page.locator("#scope").innerText(),/동작·의미 분리/);
  assert.match(await page.locator("#inspection").innerText(),/브라우저 연결 실패/);
  assert.doesNotMatch(await page.locator("#inspection").innerText(),/Playwright로 동작 확인|모델 호출 0회|undefined|NaN/);
  assert(await page.locator("#scores").isHidden());
});


test("focus-bound inspections describe the target area without exposing internal JSON",async t=>{
  const run=sample();
  Object.assign(run,{mode:"custom",separate:true,summary:null});
  const reason="검색 영역의 첫 번째 항목에 초점이 이동했습니다.";
  Object.assign(run.cases[1].agent,{
    kind:"focus-bound",target:JSON.stringify({zone:"private-zone",name:"private-name"}),
    model_calls:0,reason,proof:{mode:"browser",reason}
  });
  const {page}=await setup(t,run);
  await page.waitForSelector("#inspection");
  const inspection=await page.locator("#inspection").innerText();
  assert.match(inspection,/키보드 포커스 대상과 영역/);
  assert.equal(inspection.split(reason).length,2);
  assert.doesNotMatch(inspection,/private-zone|private-name/);
});

test("automatic recovery is opt-out for split evidence, and cannot outlive its parent",async t=>{
  const {page,requests}=await setup(t,null);
  await page.click("#new-run");
  const rescue=page.locator("#resilient");
  assert(await rescue.isChecked());
  await page.uncheck("#separate");
  assert(await rescue.isDisabled());
  assert(await rescue.isHidden());
  await page.check("#separate");
  await rescue.uncheck();
  await page.fill("#url","http://127.0.0.1:3110/");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup",{state:"hidden"});
  assert.equal(requests[0].separate,true);
  assert.equal(requests[0].resilient,false);
  await page.click("#new-run");
  assert(await rescue.isChecked());
});

test("recovery shows original and replayed captures separately",async t=>{
  const run=sample()
  Object.assign(run,{memory:true,resilient:true,recovery:true,discovery:true,separate:true})
  const stats={...run.summary.agent,retry_count:1,recovery_successes:1,recovery_rate:100,
    first_unresolved:1,recovery_yield:100,unresolved_rate:0,generated:0,mean_ms:3000}
  run.summary={agent:stats,previous:{...stats,recovery_rate:0,recovery_successes:0,recovery_yield:0}}
  const first={...run.cases[0].agent.steps[0],image:'001-first-0.jpg'}
  run.cases[0].agent.retries=[{mode:'loading',status:'incomplete',reason:'로딩이 끝난 뒤 다시 확인',labels:[],steps:[first]}]
  const {page}=await setup(t,run)
  await page.click('[data-row="0"]')
  await page.click('[data-attempt=first]')
  assert((await page.locator('#frame').getAttribute('src')).endsWith('/001-first-0.jpg'))
  assert.equal(await page.locator('[data-step]').count(),1)
  await page.click('[data-attempt=last]')
  assert.equal(await page.locator('[data-step]').count(),2)
  await page.click('[data-step="1"]')
  assert(!(await page.locator('#frame').getAttribute('src')).includes('first'))
  await page.click('[data-row="1"]')
  assert.equal(await page.locator('[data-attempt]').count(),0)
  assert.match(await page.locator('#scores').innerText(),/자동 복구 성공률/)
})

test("a new journey can compare memory recovery against the previous strategy",async t=>{
  const {page,requests}=await setup(t,null)
  await page.click("#new-run")
  assert(await page.isChecked("#memory"))
  await page.uncheck("#resilient")
  assert(await page.isDisabled("#memory"))
  assert(await page.isHidden("#memory"))
  await page.check("#resilient")
  await page.uncheck("#memory")
  await page.fill("#url","http://127.0.0.1:3840/")
  await page.click('#form button[type="submit"]')
  await page.waitForSelector("#setup",{state:"hidden"})
  assert.equal(requests[0].memory,false)
  await page.click("#new-run")
  assert(await page.isChecked("#memory"))
})

test("region-aware replay can be turned off without disabling existing recovery",async t=>{
  const {page,requests}=await setup(t,null);
  await page.click("#new-run");
  assert(await page.isChecked("#scoped"));
  await page.uncheck("#memory");
  assert(await page.isHidden("#scoped-option"));
  assert(await page.isDisabled("#scoped"));
  await page.check("#memory");
  await page.uncheck("#scoped");
  await page.fill("#url","http://127.0.0.1:3840/");
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup",{state:"hidden"});
  assert.equal(requests[0].scoped,false);
  assert.notEqual(requests[0].memory,false);
  await page.click("#new-run");
  assert(await page.isChecked("#scoped"));
});

test('conditions preview sends only the goal and is invalidated after editing', async t => {
  const {page,requests}=await setup(t,null);
  const goal="Press Tab once. Focus should reach the Help link.";
  const condition={version:2,keys:["Tab"],opener:null,expect:{
    test:"focus",name:"<b>Help</b>",role:"link",region:"footer",visible:true}};
  await page.route("**/api/journeys/preview",route=>{
    assert.deepEqual(route.request().postDataJSON(),{goal});
    return route.fulfill({json:{condition}});
  });
  await page.click("#new-run");
  await page.fill("#url","http://127.0.0.1:3444/");
  await page.fill("#goal",goal);
  await page.click("#preview-condition");
  await page.waitForSelector("#preview-result .condition");
  const result=page.locator("#preview-result");
  assert.match(await result.innerText(),/푸터.*<b>Help<\/b> 링크/);
  assert.equal(await result.locator("b").count(),0);
  assert.equal(requests.length,0);
  await page.fill("#goal","Other task");
  assert.equal(await result.textContent(),"");
  await page.uncheck("#scoped");
  assert(await page.isHidden("#compiled-option"));
  assert(await page.isHidden("#preview-tools"));
  await page.check("#scoped");
  await page.uncheck("#compiled");
  assert(await page.isHidden("#preview-tools"));
  await page.click('#form button[type="submit"]');
  await page.waitForSelector("#setup",{state:"hidden"});
  assert.equal(requests[0].compiled,false);
});

test('functional mode requires an explicit goal and keeps legacy toggles out of the request', async t=>{
  const {page,requests}=await setup(t,null)
  await page.click('#new-run')
  await page.check('#functional')
  assert.equal(await page.isVisible('#review-option'),false)
  assert.match(await page.locator('#strategy-help').innerText(),/Playwright/)
  assert.equal(await page.locator('#goal').evaluate(e=>e.required),true)
  await page.fill('#url','http://localhost:3000/')
  await page.fill('#goal','검색창에 apple을 입력하면 결과 카드가 3개만 보여야 합니다.')
  await page.click('#form button[type="submit"]')
  await page.waitForSelector('#inspection')
  assert.deepEqual(requests,[{url:'http://localhost:3000/',discover:true,functional:true,goal:'검색창에 apple을 입력하면 결과 카드가 3개만 보여야 합니다.',viewport:'mobile'}])
})

test('functional verification can be explicitly disabled only on functional runs',async t=>{
  const {page,requests}=await setup(t,null);
  await page.click('#new-run');
  assert.equal(await page.isVisible('#plan-option'),false);
  await page.check('#functional');
  assert.equal(await page.isChecked('#check-plan'),true);
  await page.uncheck('#check-plan');
  await page.fill('#url','http://localhost:3000/');
  await page.fill('#goal','Click Videos. Three results should remain.');
  await page.click('#form button[type="submit"]');
  await page.waitForSelector('#inspection');
  assert.equal(requests[0].functional,true);
  assert.equal(requests[0].checked,false);
});
