// End-to-end using a private, temporary library, no browser cookies and no public target.
// node tests/site-live.cjs [--full] [--ai [--verify | --learned-only [--train]]] or (--multi | --siglip | --semantic | --focus | --regions | --intent | --objects | --interactions) [--learned-only] [--modal]
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { setTimeout: sleep } = require("node:timers/promises");
const { tmpdir } = require("node:os");
const fs = require("node:fs/promises");
const http = require("node:http");
const path = require("node:path");
const assert = require("node:assert/strict");

async function run() {
  const modal = process.argv.includes("--modal"),
    full = process.argv.includes("--full"),
    verify = process.argv.includes("--verify"),
    train = process.argv.includes("--train"),
    interactions = process.argv.includes("--interactions"),
    objects = interactions || process.argv.includes("--objects"),
    intent = objects || process.argv.includes("--intent"),
    regions = intent || process.argv.includes("--regions"),
    focus = regions || process.argv.includes("--focus"),
    semantic = focus || process.argv.includes("--semantic"),
    siglip = semantic || process.argv.includes("--siglip"),
    multi = siglip || process.argv.includes("--multi"),
    learnedOnly = train || process.argv.includes("--learned-only"),
    ai = multi || learnedOnly || verify || process.argv.includes("--ai");
  assert.ok(
    !(multi && (verify || train)),
    "Use --multi, --siglip, --semantic, --focus, --regions, --intent, --objects or --interactions separately from --verify and --train.",
  );
  assert.ok(
    !(learnedOnly && verify),
    "Use --learned-only or --verify separately.",
  );
  const dir = await fs.mkdtemp(path.join(tmpdir(), "fp-web-test-"));
  const fixture = http.createServer((req, res) => {
    res.writeHead(200, { "Content-Type": "text/html;charset=utf-8" });
    res.end(
      '<!doctype html><html lang="ko"><head><title>사용자 설정</title><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><main><h1>화면 설정</h1><label><input type="checkbox" checked>알림 받기</label><br><button>저장</button><p hidden>숨긴 문구</p></main>' +
        (regions
          ? '<iframe title="알림 시간 설정" width="300" height="164" srcdoc="<main><h2>알림 시간 설정</h2><label><input type=checkbox checked>아침</label><button>저장</button></main>"></iframe><section id="preferences" style="min-height:140px"></section><script>document.querySelector("#preferences").attachShadow({mode:"open"}).innerHTML = "<main><h2>화면 설정</h2><label><input type=checkbox checked>큰 글씨</label><button>저장</button></main>"</script>'
          : "") +
        (modal
          ? '<dialog style="width:320px;height:220px"><h2>알림 설정</h2><button role="switch" aria-checked="true">소리</button><button role="switch" aria-checked="false">진동</button><button>저장</button></dialog><script>document.querySelector("dialog").showModal()</script>'
          : "") +
        "</body></html>",
    );
  });
  let app, browser;
  try {
    fixture.listen(0, "127.0.0.1");
    await once(fixture, "listening");
    const target = "http://127.0.0.1:" + fixture.address().port + "/";
    const port = process.env.FRAMEPICK_TEST_PORT || "4887",
      url = "http://127.0.0.1:" + port;
    // Never submit to a previous instance if the test port is already busy.
    if (await fetch(url).catch(() => null)) throw Error("test port busy");
    app = spawn("./start.sh", [], {
      cwd: path.join(__dirname, ".."),
      env: {
        ...process.env,
        FRAMEPICK_DATA: dir,
        FRAMEPICK_PORT: port,
        FRAMEPICK_AI: ai ? "on" : "off",
        FRAMEPICK_MODEL: "4b",
        FRAMEPICK_VISION: ai ? "on" : "off",
      },
      stdio: "inherit",
    });
    for (let n = 0; n < 80; n++) {
      assert.equal(app.exitCode, null);
      if ((await fetch(url + "/api/sites").catch(() => null))?.ok) break;
      await sleep(150);
    }
    assert.equal(app.exitCode, null);
    browser = await chromium.launch();
    const page = await browser.newPage({
      viewport: { width: 1280, height: 842 },
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.setDefaultTimeout(13000);
    await page.goto(url + "/?page=web");
    await page.locator("#site-url").fill(target);
    await page.locator("#site-local").check();
    await page.locator("#site-full").setChecked(full);
    const cross = page.locator("#site-verify");
    assert.equal(await cross.isChecked(), false);
    const multiControl = page.locator("#site-multi");
    assert.equal(await multiControl.isChecked(), false);
    let multiCount, primaryCount, objectCount;
    if (multi) {
      const config = await fetch(url + "/api/sites").then((r) => r.json());
      const key = interactions
        ? "interactions"
        : objects
          ? "objects"
          : intent
            ? "intent"
            : regions
              ? "regions"
              : focus
                ? "focus"
                : semantic
                  ? "semantic"
                  : siglip
                    ? "siglip"
                    : "multi";
      multiCount = config[key + "Count"];
      primaryCount = objects ? config.intentCount : multiCount;
      objectCount = config.objectsCount;
      assert.ok(config[key + "Ready"] && multiCount > 0);
      await multiControl.check();
      if (siglip && config.multiReady)
        await page.locator("#site-siglip").check();
      const textControl = page.locator("#site-semantic");
      assert.ok(!(await textControl.isChecked()));
      if (semantic) await textControl.check();
      assert(!(await page.locator("#site-focus").isChecked()));
      if (focus) await page.locator("#site-focus").check();
      assert(!(await page.locator("#site-regions").isChecked()));
      if (regions) await page.locator("#site-regions").check();
      assert(!(await page.locator("#site-intent").isChecked()));
      if (intent) await page.locator("#site-intent").check();
      assert(!(await page.locator("#site-objects").isChecked()));
      if (objects) await page.locator("#site-objects").check();
      assert(!(await page.locator("#site-interactions").isChecked()));
      if (interactions) await page.locator("#site-interactions").check();
      assert.ok(await cross.isDisabled());
      assert.ok(
        (await page.locator("#site-multi-info").innerText()).includes(
          multiCount.toLocaleString("ko-KR"),
        ),
      );
    }
    if (learnedOnly) {
      await page.locator("#site-learned-only").check();
      assert.ok(await cross.isDisabled());
      assert.ok(await page.locator("#site-learned-info").isVisible());
    }
    if (verify) {
      await cross.check();
      assert.ok(await page.locator("#site-verify-info").isVisible());
    }
    await page.locator("#site-expect").fill("화면 설정");
    await page.locator("#site-run").click();
    await page.locator(".wc-assert").waitFor({ timeout: 115000 });
    assert.match(await page.locator(".wc-assert").textContent(), /문구 확인/);
    if (ai) await page.locator(".wc-type").waitFor();
    const d = await fetch(url + "/api/sites/1").then((r) => r.json());
    assert.equal(d.result.assertion.passed, true);
    assert.equal(!!d.result.lighthouse, full);
    if (full) assert.equal(typeof d.result.lighthouse.performance, "number");
    assert.equal(!!d.result.category, ai);
    if (ai && !multi)
      assert.ok(
        [
          "viewport-intent-v2",
          "full-dom-v1",
          "visual-index-v1",
          "visual-hybrid-v1",
        ].includes(d.result.classifier),
        d.result.classifier,
      );
    assert.equal(d.verifyAI, verify);
    assert.equal(!!d.learnedOnly, learnedOnly);
    const learning = d.result.learning;
    assert.equal(!!d.multiLabel, multi);
    assert.equal(!!d.siglip, siglip);
    assert.equal(!!d.semantic, semantic);
    assert.equal(!!learning?.semantic, semantic);
    assert.equal(!!d.focus, focus);
    assert.equal(!!learning?.focus, focus);
    assert.equal(!!d.interactions, interactions);
    assert.equal(!!learning?.interactions, interactions);
    if (interactions) {
      const info = learning.interactions;
      assert.equal(info.trainingCount, multiCount);
      assert(info.modelId && info.screens > 0);
      assert.equal(typeof info.applied, "boolean");
      assert(Array.isArray(info.reviewCandidates));
      assert(Number.isFinite(info.ms) && info.ms >= 0);
      assert(Array.isArray(info.items));
      assert.match(
        await page.locator("#site-history-button").innerText(),
        /상호작용·부가 유형 재학습/,
      );
      assert.match(
        await page.locator(".wc-interactions").innerText(),
        /Playwright 탐색/,
      );
      for (const row of info.items) {
        assert(["focus", "hover", "details"].includes(row.event));
        assert.equal(row.origin, row.event === "details" ? "replica" : "page");
        assert(
          row.box.length === 4 &&
            row.box.every((x) => Number.isFinite(x) && x >= 0 && x <= 1),
        );
        assert.equal(typeof row.delta.changed, "boolean");
        if (row.task)
          assert(
            Number.isFinite(row.score) && row.score >= 0 && row.score <= 1,
          );
      }
      assert.equal(
        await page.locator("[data-interaction]").count(),
        info.items.length,
      );
      if (info.items.length) {
        await page.locator(".wc-interactions summary").click();
        await page.locator("[data-interaction]").last().click();
        assert(
          await page.locator(".wc-interactions .wc-region-map i").isVisible(),
        );
        assert.equal(
          await page
            .locator("[data-interaction]")
            .last()
            .getAttribute("aria-pressed"),
          "true",
        );
      }
    }
    assert.equal(!!d.objects, objects);
    assert.equal(!!learning?.objects, objects);
    if (objects) {
      const detail = learning.objects;
      assert(detail.modelId);
      for (const key of ["positiveCount", "trainingCount", "detectorCount"])
        assert(Number.isInteger(detail[key]) && detail[key] > 0, key);
      assert.equal(detail.trainingCount, objectCount);
      assert.match(
        await page.locator("#site-history-button").textContent(),
        /UI 객체·모달 전후 비교/,
      );
      assert.match(
        await page.locator(".wc-transition").innerText(),
        /모달 전후 비교/,
      );
      assert(Number.isFinite(detail.transition.ms));
      assert.equal(typeof detail.transition.compared, "boolean");
      assert.equal(typeof detail.transition.available, "boolean");
      if (detail.transition.compared) {
        assert(detail.transition.before && detail.transition.after);
      }
      assert(Array.isArray(detail.items));
      assert(
        detail.items.every(
          (row) => row.box.length === 4 && row.score >= 0 && row.score <= 1,
        ),
      );
      assert.equal(
        await page.locator("[data-object-box]").count(),
        detail.items.length,
      );
      if (detail.items.length) {
        await page.locator(".wc-objects summary").click();
        await page.locator('[data-object="0"]').click();
        assert.equal(
          await page.locator("[data-object-box].selected").count(),
          1,
        );
      }
    }
    assert.equal(!!d.intent, intent);
    assert.equal(!!learning?.intent, intent);
    if (intent) {
      const detail = learning.intent;
      assert(detail.modelId);
      for (const key of ["modalCount", "trainingCount", "reviewedCount"])
        assert(Number.isInteger(detail[key]) && detail[key] > 0, key);
      assert.equal(detail.modal, learning.focus.modal);
      assert.match(
        await page.locator("#site-history-button").textContent(),
        /모달 목적·부가 유형 개선/,
      );
      assert.match(await page.locator(".wc-intent").innerText(), /모달 목적/);
      if (modal) {
        assert.equal(detail.purpose, "preferences");
        assert(
          Number.isFinite(detail.confidence) &&
            detail.confidence >= 0 &&
            detail.confidence <= 1,
        );
        assert.match(await page.locator(".wc-intent").innerText(), /세부 설정/);
      } else {
        assert.equal(detail.purpose, null);
        assert.equal(detail.confidence, null);
        assert.match(await page.locator(".wc-intent").innerText(), /해당 없음/);
      }
    }
    assert.equal(!!d.regions, regions);
    assert.equal(!!learning?.regions, regions);
    if (regions) {
      const detail = learning.regions;
      assert(detail.modelId && Number.isInteger(detail.activeCount));
      if (modal) {
        // showModal makes the background inert. Only the front layer can be active.
        assert.equal(detail.frames, 0);
        assert.equal(detail.shadows, 0);
        assert.equal(detail.items[0].kind, "dialog");
        assert.equal(detail.items[0].primary, true);
      } else {
        assert(detail.frames >= 1 && detail.shadows >= 1);
      }
      assert(detail.items.length > 0);
      assert(
        detail.items.every(
          (row) => row.box.length === 4 && row.box.every(Number.isFinite),
        ),
      );
      assert(detail.uncertainty >= 0 && detail.uncertainty <= 1);
      assert.equal(typeof detail.review, "boolean");
      assert.match(await page.locator(".wc-regions").innerText(), /불확실성/);
      await page.locator(".wc-regions summary").click();
      assert.equal(
        await page.locator("[data-region]").count(),
        detail.items.length,
      );
      const config = await fetch(url + "/api/sites").then((r) => r.json());
      assert.equal(
        config.reviewQueue.some((row) => row.id === d.id),
        detail.review,
      );
      console.log(
        "Live regions",
        detail.frames,
        detail.shadows,
        detail.items.length,
        detail.uncertainty,
        detail.review,
      );
    }
    if (focus) {
      const detail = learning.focus;
      if (modal) {
        assert.equal(detail.modal, true);
        assert.equal(detail.foreground, "설정");
        assert.equal(detail.foreground, d.result.category);
        assert(detail.background);
        assert.equal(learning.mode, "primary");
        console.log(
          "Live modal focus and background",
          detail.foreground,
          detail.background,
        );
      }
      assert.equal(typeof detail.modal, "boolean");
      assert(
        detail.modelId &&
          Number.isInteger(detail.hardPairs) &&
          detail.hardPairs > 0,
      );
      assert(Array.isArray(detail.secondary));
      assert.match(
        await page.locator(".wc-focus").innerText(),
        detail.modal ? /활성 모달 ·/ : /활성 모달 없음/,
      );
      assert.match(
        await page.locator("#site-history-button").textContent(),
        /모달 분리·대조 학습/,
      );
    }
    if (semantic) {
      if (!focus) assert.equal(learning.model, "SigLIP · Image + Text");
      const { matches, prompts, weight } = learning.semantic;
      assert.equal(prompts, 60);
      assert.ok(Number.isFinite(weight));
      assert.equal(matches.length, 3);
      const rows = await page.locator(".wc-semantic li").allInnerTexts();
      assert.deepEqual(
        rows,
        matches.map(
          ({ category, similarity }) => category + " " + similarity.toFixed(4),
        ),
      );
      assert.match(
        await page.locator(".wc-semantic").innerText(),
        /평균 코사인 유사도/,
      );
      assert.match(
        await page.locator("#site-history-button").textContent(),
        /이미지·텍스트 비교/,
      );
    }
    if (multi) {
      assert.equal(learning.count, primaryCount);
      assert.ok(
        typeof learning.multiId === "string" && learning.multiId.length > 0,
      );
      if (siglip) {
        assert.ok(learning.model.includes("SigLIP"));
        assert.ok(
          typeof learning.siglipId === "string" && learning.siglipId.length > 0,
        );
        assert.match(
          await page.locator("#site-history-button").textContent(),
          /SigLIP/,
        );
      } else assert.ok(learning.model.includes("Multi-label"));
      const labels = d.result.categories;
      assert.ok(
        labels.length >= 1 &&
          labels.length <= 3 &&
          labels.length === new Set(labels).size,
      );
      assert.equal(labels[0], d.result.category);
      assert.ok(
        (await page.locator(".wc-multi .wc-type").innerText()).includes(
          labels[0],
        ),
      );
      assert.ok(
        (await page.locator(".wc-additional").innerText()).includes(
          labels.slice(1).join(" · ") || "없음",
        ),
      );
      await page.locator("#site-correct").click();
      await page
        .locator("#modal .wc-unlearn")
        .filter({ hasText: "기존 개인화 모델" })
        .waitFor();
      await page.keyboard.press("Escape");
      console.log("Multi-label", labels, learning.count, learning.multiId);
    }
    if (learnedOnly) {
      assert.equal(learning?.mode, "primary");
      if (!multi) assert.equal(d.result.classifier, "visual-index-v1");
      assert.equal(d.result.category, learning.category);
      assert.equal(learning.qwen, null);
      assert.ok(learning.neighbors.length > 0);
    }
    if (learning) {
      assert.ok(ai);
      assert.ok(["primary", "assist", "hybrid"].includes(learning.mode));
      const matches = page.locator(".wc-match");
      const summary = page.locator(".wc-learning summary");
      await summary.press("Enter");
      const expected = learning.neighbors.slice(0, 3);
      assert.equal(await matches.count(), expected.length);
      assert.ok((await summary.innerText()).includes(learning.category));
      for (const [i, n] of expected.entries()) {
        assert.match(n.id, /^[0-9a-f]{16}$/);
        const button = matches.nth(i);
        assert.ok((await button.textContent()).includes(n.title));
        assert.ok((await button.textContent()).includes(n.category));
        assert.ok(
          (await button.textContent()).includes(
            (100 * n.similarity).toFixed(1) + "%",
          ),
        );
        await button.locator("img[src]").evaluate((img) => img.decode());
        await button.press("Enter");
        assert.equal(
          await page.locator("#modal img").getAttribute("src"),
          "/api/sites/reference/" + n.id,
        );
        await page.keyboard.press("Escape");
      }
      await summary.click();
      console.log(
        "Learned classification",
        learning.mode,
        learning.category,
        expected.length,
        "reference images",
      );
    }
    if (verify) {
      const c = d.result.crossCheck;
      assert.ok(c.category && d.result.timings.ai > 0);
      assert.equal(
        c.status,
        c.category === d.result.category ? "agree" : "disagree",
      );
      const row = page.locator(".wc-cross");
      assert.equal(await row.getAttribute("data-status"), c.status);
      assert.ok(
        (await row.textContent()).includes("‘" + d.result.category + "’"),
      );
      assert.ok((await row.textContent()).includes("‘" + c.category + "’"));
      assert.match(
        await row.innerText(),
        c.status === "agree" ? /일치/ : /검토 필요/,
      );
      console.log("AI cross-check", d.result.classifier, c.category, c.status);
    } else assert.ok(!d.result.crossCheck);
    console.log(
      "Real UI",
      d.result.category,
      d.result.lighthouse?.performance,
      d.elapsed_ms,
    );
    for (const tab of await page.locator("#site-out [role=tab]").all()) {
      await tab.click();
      assert((await page.locator("#site-detail").textContent()).length > 15);
    }
    const download = page.waitForEvent("download");
    await page.locator("#site-export").click();
    const saved = JSON.parse(
      await fs.readFile(await (await download).path(), "utf8"),
    );
    assert.equal(saved.result.title, d.result.title);
    assert(!saved.result.evidence);
    assert.equal(saved.verifyAI, verify);
    assert.deepEqual(saved.result.crossCheck, d.result.crossCheck);
    assert.deepEqual(saved.result.learning, learning);
    assert.equal(!!saved.learnedOnly, learnedOnly);
    assert.equal(!!saved.multiLabel, multi);
    assert.equal(!!saved.siglip, siglip);
    assert.equal(!!saved.semantic, semantic);
    assert.equal(!!saved.focus, focus);
    assert.equal(!!saved.regions, regions);
    assert.equal(!!saved.intent, intent);
    assert.equal(!!saved.objects, objects);
    assert.equal(!!saved.interactions, interactions);
    assert.deepEqual(saved.result.categories, d.result.categories);
    if (train) {
      const state = () =>
        fetch(url + "/api/sites/training/state").then((r) => r.json());
      const original = await state();
      assert.ok(original.ready);
      assert.equal(
        original.validationReady,
        true,
        "Validation data and MLflow must be available",
      );
      assert.deepEqual(original.experiments, []);
      assert.equal(original.changes.length, 0);
      assert.equal(original.labels.length, 10);
      assert.equal(original.active, 0);
      const category = original.labels.find((c) => c !== d.result.category);
      await page.locator("#site-correct").click();
      await page
        .locator('#site-correction-choices input[value="' + category + '"]')
        .check();
      await page.locator("#site-save-correction").click();
      const badge = page.locator(".wc-change-list b");
      await badge.filter({ hasText: "반영 대기" }).waitFor();
      const queued = await state();
      assert.ok(queued.dirty);
      assert.equal(queued.changes[0].category, category);
      assert.equal(queued.changes[0].original, d.result.category);
      await page.locator("#site-fit").click();
      const latestRun = page.locator("#site-experiments > .wc-experiment");
      await latestRun.waitFor({ timeout: 90000 });
      const fitted = await state();
      const [trial] = fitted.experiments;
      assert.ok(
        trial.runId && trial.size > 0 && typeof trial.reason === "string",
      );
      assert.equal(trial.count, 1);
      assert.ok(trial.fitMs >= 0 && trial.validationMs >= 0);
      for (const n of [
        trial.before,
        trial.after,
        trial.localBefore,
        trial.localAfter,
      ])
        assert.ok(Number.isInteger(n) && n >= 0 && n <= trial.size);
      const accepted =
        trial.after >= trial.before && trial.localAfter >= trial.localBefore;
      assert.equal(trial.decision, accepted ? "accepted" : "rejected");
      assert.equal(
        await latestRun.getAttribute("data-decision"),
        trial.decision,
      );
      assert.equal(fitted.active, Number(accepted));
      assert.equal(fitted.dirty, !accepted);
      const status = accepted ? "반영됨" : "반영 대기";
      assert.equal(await badge.innerText(), status);
      const tableRows = latestRun.locator(".wc-validation tbody tr");
      for (const [i, [oldScore, newScore]] of [
        [trial.before, trial.after],
        [trial.localBefore, trial.localAfter],
      ].entries()) {
        const cells = tableRows.nth(i).locator("td");
        assert.equal(
          await cells.nth(0).textContent(),
          oldScore + "/" + trial.size,
        );
        assert.equal(
          await cells.nth(1).textContent(),
          newScore + "/" + trial.size,
        );
      }
      const t = trial.tuning;
      assert.ok(t && t.size > 0 && t.ms >= 0 && t.trials > 0);
      assert.ok(
        Number.isInteger(t.bestTrial) &&
          t.bestTrial >= 0 &&
          t.bestTrial < t.trials,
      );
      assert.ok(Number.isInteger(t.seed));
      for (const metric of [
        t.accuracy,
        t.balancedAccuracy,
        t.localAccuracy,
        t.localBalancedAccuracy,
        t.score,
      ])
        assert.ok(Number.isFinite(metric) && metric >= 0 && metric <= 1);
      for (const key of [
        "balance",
        "decay",
        "correction_weight",
        "regularization",
        "fusion_strength",
      ])
        assert.ok(Number.isFinite(t.params[key]), key);
      assert.ok(
        t.params.fusion_strength >= 0.1 && t.params.fusion_strength <= 0.36,
      );
      assert.equal(t.folds.length, 5);
      const sumFold = (key) => t.folds.reduce((sum, row) => sum + row[key], 0);
      assert.equal(sumFold("size"), t.size);
      assert.ok(Math.abs(sumFold("hits") / t.size - t.accuracy) < 0.00011);
      assert.ok(
        Math.abs(sumFold("localHits") / t.size - t.localAccuracy) < 0.00011,
      );
      for (const [i, fold] of t.folds.entries()) {
        assert.equal(fold.number, i + 1);
        assert.equal(fold.size + fold.trainSize, t.size);
        for (const attr of ["calls", "hits", "localHits"])
          assert.ok(
            Number.isInteger(fold[attr]) &&
              fold[attr] >= 0 &&
              fold[attr] <= fold.size,
          );
      }
      const baseCount = t.classes.reduce((sum, c) => sum + c.base, 0);
      assert.ok(
        baseCount >= learning.count && baseCount <= learning.count + t.size,
      );
      assert.equal(t.classes.length, original.labels.length);
      assert.equal(
        t.classes.reduce((n, c) => n + c.corrections, 0),
        trial.count,
      );
      assert.ok(
        t.classes.every(
          (c) =>
            original.labels.includes(c.label) &&
            c.base >= 0 &&
            c.classWeight > 0 &&
            (!c.corrections || c.feedbackWeight > 0),
        ),
      );
      const tune = latestRun.locator(".wc-tuning");
      await tune.locator("summary").first().click();
      assert.ok((await tune.innerText()).includes("Trial #" + t.bestTrial));
      assert.ok((await tune.innerText()).includes("화면 " + t.size + "장"));
      const metrics = [
        ["자동 분류 · 평균 재현율", t.balancedAccuracy, 40],
        ["자동 분류 · 정확도", t.accuracy, 30],
        ["단독 분류 · 평균 재현율", t.localBalancedAccuracy, 20],
        ["단독 분류 · 정확도", t.localAccuracy, 10],
      ];
      const computed = metrics.reduce((s, [, n, w]) => s + (n * w) / 100, 0);
      assert.ok(
        Math.abs(t.score - computed) < 0.00011,
        "The reported Optuna score must match all four weighted metrics.",
      );
      assert.deepEqual(
        await tune.locator(".wc-tune-scores tbody tr > *").allTextContents(),
        metrics.flatMap(([label, n, w]) => [
          label,
          n.toLocaleString("ko-KR", {
            style: "percent",
            maximumFractionDigits: 1,
          }),
          w + "%",
        ]),
      );
      const folds = tune.locator(".wc-folds");
      await folds.locator("summary").click();
      assert.ok((await folds.innerText()).includes("0.15 이상"));
      assert.equal(await folds.locator("tbody tr").count(), t.folds.length);
      for (const [i, f] of t.folds.entries()) {
        const cells = folds.locator("tbody tr").nth(i).locator("th,td");
        assert.deepEqual(
          await cells.allTextContents(),
          [f.number, f.trainSize, f.size, f.hits, f.localHits, f.calls].map(
            String,
          ),
        );
      }
      assert.equal(
        await tune.locator(".wc-tune-params dd").last().getAttribute("title"),
        String(t.params.fusion_strength),
      );
      await tune.locator(".wc-class-weights summary").click();
      assert.ok(
        (await tune.innerText()).includes("기본 화면 " + baseCount + "장"),
      );
      const weights = tune.locator(".wc-class-weights tbody tr");
      assert.equal(await weights.count(), t.classes.length);
      for (const [i, entry] of t.classes.entries()) {
        const row = weights.nth(i);
        assert.equal(await row.locator("th").innerText(), entry.label);
        assert.equal(
          (await row.locator("td").last().innerText()) === "—",
          !entry.corrections,
        );
      }
      await tune.locator("summary").first().click();
      console.log("Optuna", t.trials, "trials, selected", t.bestTrial);
      await latestRun.locator(".wc-run-details summary").click();
      assert.ok((await latestRun.innerText()).includes(trial.runId));
      console.log("MLflow validation", trial.decision, trial.runId);
      const progress = await page
        .locator("#site-training-progress")
        .innerText();
      assert.ok(
        progress.includes(accepted ? "검증을 통과" : "기존 모델을 유지"),
      );
      await page.locator(".wc-change-open").click();
      await page
        .locator("#site-correction-status")
        .filter({ hasText: status })
        .waitFor();
      const latest = await fetch(url + "/api/sites/1").then((r) => r.json());
      assert.equal(latest.result.category, d.result.category);
      assert.equal(latest.correction.category, category);
      assert.equal(latest.correction.applied, accepted);
      // Prove the next real browser capture uses the classifier, not just the badge.
      await page.locator("#site-run").click();
      await page.waitForURL(/run=2(?:$|&)/, { timeout: 50000 });
      await page
        .locator(".wc-learning small")
        .filter({ hasText: "검사 당시 반영한 수정 " + Number(accepted) + "건" })
        .waitFor({ state: "attached", timeout: 50000 });
      await page
        .locator("#site-correction-status")
        .filter({ hasText: "같은 캡처" })
        .waitFor({ timeout: 50000 });
      const next = await fetch(url + "/api/sites/2").then((r) => r.json());
      assert.equal(next.status, "done");
      assert.equal(next.result.trainingCount, Number(accepted));
      assert.equal(next.duplicateCorrection.id, 1);
      assert.equal(next.duplicateCorrection.applied, accepted);
      if (accepted) {
        assert.equal(next.result.learning.baseCategory, learning.category);
        assert.ok(
          await page
            .locator(".wc-learning")
            .filter({ hasText: "단독 예측" })
            .count(),
        );
      } else {
        assert.equal(next.result.learning.category, learning.category);
      }
      assert.equal(
        next.result.learning.count,
        accepted ? baseCount + trial.count : learning.count,
      );
      assert.ok(!next.result.warning.includes("재학습 모델"));
      await page.locator("#site-training").click();
      if (accepted) await page.locator("#site-reset").click();
      else {
        await badge.waitFor();
        assert.ok(await page.locator("#site-reset").isDisabled());
      }
      await badge.filter({ hasText: "반영 대기" }).waitFor();
      const reset = await state();
      assert.equal(reset.active, 0);
      assert.ok(reset.dirty);
      assert.equal(reset.changes.length, 1);
      await page.locator(".wc-undo").click();
      await page
        .locator("#site-training-progress")
        .filter({ hasText: "수정을 철회했습니다." })
        .waitFor();
      const undone = await state();
      assert.equal(undone.changes.length, 0);
      assert.equal(undone.experiments[0].runId, trial.runId);
      await page.keyboard.press("Escape");
      assert.ok(await page.locator("#site-correction-status").isHidden());
      console.log(
        "Training correction, validation, model selection, original result preservation and undo passed.",
      );
    }
    await page.locator("#site-full").uncheck();
    if (ai) await page.locator("#site-ai").uncheck();
    assert.equal(await cross.isChecked(), false);
    assert.ok(await cross.isDisabled());
    await page.locator("#site-expect").fill("저장");
    await page.locator("#site-run").click();
    await page
      .locator(".wc-assert")
      .filter({ hasText: "저장" })
      .waitFor({ timeout: 50000 });
    const quick = await fetch(url + "/api/sites/" + (train ? 3 : 2)).then((r) =>
      r.json(),
    );
    assert.equal(quick.useAI, false);
    assert.equal(quick.verifyAI, false);
    assert.ok(!quick.result.crossCheck);
    assert.ok(!quick.result.learning);
    assert.ok(!quick.learnedOnly);
    assert.ok(
      !quick.multiLabel &&
        !quick.siglip &&
        !quick.semantic &&
        !quick.focus &&
        !quick.regions &&
        !quick.intent &&
        !quick.objects &&
        !quick.interactions,
    );
    assert.ok(await page.locator("#site-focus").isHidden());
    assert.equal(await page.locator(".wc-focus").count(), 0);
    assert.ok(await page.locator("#site-regions").isHidden());
    assert.equal(await page.locator(".wc-regions").count(), 0);
    assert.ok(await page.locator("#site-intent").isHidden());
    assert.equal(await page.locator(".wc-intent").count(), 0);
    assert.ok(await page.locator("#site-interactions").isHidden());
    assert.equal(await page.locator(".wc-interactions").count(), 0);
    assert.ok(await page.locator("#site-objects").isHidden());
    assert.equal(await page.locator(".wc-objects").count(), 0);
    assert.ok(await page.locator("#site-semantic").isHidden());
    assert.equal(await page.locator(".wc-semantic").count(), 0);
    assert.ok(await multiControl.isHidden());
    assert.ok(await page.locator("#site-learned-only").isHidden());
    assert.equal(await page.locator(".wc-learning").count(), 0);
    assert.equal(quick.result.timings.ai, 0);
    assert.equal(quick.result.category, null);
    console.log("Browser only", quick.elapsed_ms);
    await page.locator("#site-compare").click();
    await page.locator("#site-diff table").waitFor({ timeout: 5000 });
    assert((await page.locator("#site-diff").textContent()).length > 30);
    if (ai)
      assert.match(
        await page.locator("#site-diff").textContent(),
        multi ? /부가 유형/ : /AI 추정 유형/,
      );
    if (verify)
      assert.match(
        await page.locator("#site-diff").textContent(),
        /AI 교차 확인/,
      );
    await page.keyboard.press("Escape");
    await page.locator("#site-import").click();
    await page.waitForFunction(
      async () =>
        (await fetch("/api/library").then((r) => r.json())).items.length === 1,
    );
    assert.deepEqual(errors, []);
    console.log("Capture, tabs, JSON, repeat, comparison and import passed.");
  } finally {
    await browser?.close();
    if (app && app.exitCode === null) {
      app.kill();
      await once(app, "close");
    }
    fixture.close();
    await fs.rm(dir, { recursive: true, force: true });
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
