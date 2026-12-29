// Generate runnable Node tests from a bounded action plan. All executable code
// is part of Framepick. Model output can select a probe, never supply code.
import { AssertionError } from "node:assert";
import { spawnSync } from "node:child_process";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { scenarios } from "../evaluation/fold_qa_scenarios.mjs";

const kinds = new Set([
  "items-visible",
  "input-stable",
  "input-visible",
  "edit-retained",
  "dialog-changed",
  "scroll",
  "focus-return",
  "dialog-open",
]);
const keys = new Set([
  "Enter",
  "Tab",
  "Escape",
  "Space",
  "Backspace",
  "ArrowDown",
  "ArrowUp",
  "ArrowLeft",
  "ArrowRight",
  "End",
  "Home",
  "Shift+Tab",
  "Control+k",
]);
const elapsed = (start) => Math.round((performance.now() - start) * 100) / 100;

function sanitize(config) {
  if (
    !["mobile", "desktop"].includes(config?.viewport) ||
    !Array.isArray(config.steps) ||
    config.steps.length > 8
  )
    throw Error("Invalid steps");
  const steps = config.steps.map(({ action, selector = "", value = "" }, i) => {
    if (
      !["click", "fill", "press", "scroll"].includes(action) ||
      typeof selector !== "string" ||
      selector.length > 200 ||
      (action !== "scroll" && !selector.trim()) ||
      (action === "press" && !keys.has(value)) ||
      (action === "scroll" &&
        (typeof value !== "string" || !/^-?\d{1,4}$/.test(value) || Math.abs(Number(value)) > 5000))
    )
      throw Error("Invalid action");
    // Selectors can themselves contain a form value or token. Leave an
    // explicit placeholder for these in addition to externalizing all fills.
    const privateSelector =
      /(?:password|passwd|api.?key|token|secret|authorization|https?:\/\/|\[\s*(?:href|value)\s*[*~|^$]?=)/i.test(
        selector,
      ) ||
      config.steps.some(
        (other) => other.action === "fill" && other.value && selector.includes(other.value),
      );
    const step = privateSelector
      ? { action, selectorEnv: "FRAMEPICK_QA_SELECTOR_" + (i + 1) }
      : { action, selector };
    if (action === "fill") step.input = "FRAMEPICK_QA_FILL_" + (i + 1);
    if (action === "scroll" || action === "press") step.value = value;
    return step;
  });
  return { viewport: config.viewport, steps };
}

export function sourceFor({ mode, plans: raw, config }) {
  if (!["custom", "fold"].includes(mode) || !Array.isArray(raw) || raw.length > 80)
    throw Error("Invalid replay plan");
  const unique = new Map();
  for (const { kind, scenario } of raw) {
    if (
      !kinds.has(kind) ||
      (mode === "fold" ? !scenarios.some((s) => s.id === scenario) : scenario !== "local")
    )
      throw Error("Invalid replay probe");
    unique.set(scenario + "/" + kind, { scenario, kind });
  }
  const plans = [...unique.values()];
  const local = mode === "custom" ? sanitize(config) : null;
  const note = local
    ? "Set FRAMEPICK_QA_URL and any FRAMEPICK_QA_FILL_n / FRAMEPICK_QA_SELECTOR_n variables below."
    : "Use FRAMEPICK_QA_PORT=4731 for the earlier build. The fixed build uses 4732.";
  // This file also works when downloaded outside the repository. The runner
  // resolves Playwright and the read-only browser policy from the local checkout.
  const source = `// Run from Framepick root with node --test <path>/regression.mjs
// ${note}
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const { replayPool, paired } = await import(pathToFileURL(resolve("audit/qa-regression.mjs")));
const plans = ${JSON.stringify(plans, null, 2)};
const settings = ${JSON.stringify(local, null, 2)};
const pool = replayPool(settings);

function check(result) {
  if (typeof result.defect !== "boolean") throw Error("측정 근거 부족 · " + result.reason);
  assert.equal(result.defect, false, result.reason);
}

if (!settings && process.env.FRAMEPICK_QA_PAIRED === "1") {
  try {
    console.log(JSON.stringify(await paired(pool, plans, check)));
  } finally { await pool.close(); }
} else {
  const { test, after } = await import("node:test");
  after(() => pool.close());
  for (const plan of plans) {
    test(plan.scenario + " · " + plan.kind, async () => {
      const port = Number(process.env.FRAMEPICK_QA_PORT || 4732);
      check(await pool.measure(plan, port));
    });
  }
}
`;
  return { plans, source };
}

export async function paired(pool, plans, check) {
  const results = [];
  for (const plan of plans) {
    const item = { ...plan };
    for (const [key, port] of [
      ["before", 4731],
      ["after", 4732],
    ]) {
      const start = performance.now();
      try {
        const result = await pool.measure(plan, port);
        try {
          check(result);
          item[key] = "pass";
        } catch (error) {
          item[key] = error instanceof AssertionError && result.defect === true ? "fail" : "error";
        }
      } catch {
        item[key] = "error";
      }
      item[key + "_ms"] = elapsed(start);
    }
    results.push(item);
  }
  return results;
}

function customConfig(settings) {
  const url = process.env.FRAMEPICK_QA_URL;
  if (!url) throw Error("FRAMEPICK_QA_URL에 로컬 주소를 지정하세요.");
  const steps = settings.steps.map((step) => {
    const selector = step.selectorEnv ? process.env[step.selectorEnv] : step.selector;
    if (step.selectorEnv && (!selector?.trim() || selector.length > 200))
      throw Error(step.selectorEnv + "에 CSS 선택자를 지정하세요.");
    if (!step.input) return { ...step, selector };
    const value = process.env[step.input];
    if (value === undefined || value.length > 400)
      throw Error(step.input + "에 테스트 값을 지정하세요.");
    return { ...step, selector, value };
  });
  return { ...settings, url, steps, checks: [] };
}

export function replayPool(settings) {
  const browsers = new Map();
  let guard;
  return {
    async measure({ scenario, kind }, port) {
      const { custom, target, launch } = await import("./qa.mjs");
      const { install, observe, verify } = await import("./qa-probes.mjs");
      const spec = settings
        ? custom(customConfig(settings))
        : scenarios.find((s) => s.id === scenario);
      if (!spec || !kinds.has(kind) || (!settings && ![4731, 4732].includes(port)))
        throw Error("Invalid replay target");
      const url = await target(
        settings ? spec.url : new URL(spec.path, "http://127.0.0.1:" + port).href,
      );
      if (settings && !guard) {
        const { createGuard } = await import("./guard.mjs");
        guard = await createGuard(url, {
          allowLocal: true,
          localOnly: true,
          appPort: Number(process.env.FRAMEPICK_PORT || 4699),
          trackingPort: Number(process.env.FRAMEPICK_TRACKING_PORT || 4807),
        });
      }
      if (!browsers.has(spec.engine))
        browsers.set(spec.engine, await launch(spec.engine, guard?.proxy));
      const context = await browsers.get(spec.engine).newContext({
        viewport: spec.viewport,
        isMobile: spec.mobile,
        hasTouch: spec.mobile,
        deviceScaleFactor: 1,
        reducedMotion: "reduce",
        locale: "ko-KR",
        acceptDownloads: false,
        serviceWorkers: "block",
      });
      try {
        const origin = new URL(url).origin;
        await context.route("**/*", (route) => {
          const req = route.request();
          const ok =
            new URL(req.url()).origin === origin &&
            ["GET", "HEAD", "OPTIONS"].includes(req.method());
          return ok ? route.continue() : route.abort("blockedbyclient");
        });
        await context.routeWebSocket("**/*", (ws) => ws.close());
        const page = await context.newPage();
        page.setDefaultTimeout(4500);
        await install(page);
        const response = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 15000 });
        if (!response?.ok() || new URL(page.url()).origin !== origin)
          throw Error("Page unavailable");
        const state = await spec.prepare?.(page);
        if (!spec.prepare) await page.waitForTimeout(250);
        await page.evaluate(() => document.fonts.ready);
        const before = await observe(page);
        await spec.act(page, state);
        const after = await observe(page);
        return verify(kind, before, after);
      } finally {
        await context.close();
      }
    },
    async close() {
      try {
        await Promise.all([...browsers.values()].map((browser) => browser.close()));
      } finally {
        await guard?.close();
      }
    },
  };
}

async function generate(directory, input) {
  const start = performance.now();
  const { source, plans } = sourceFor(input);
  let results = [];
  if (plans.length) {
    await writeFile(join(directory, "regression.mjs"), source, { mode: 0o600, flag: "wx" });
    if (input.mode === "fold") {
      // Feed the exact bytes written above to a fresh process. Never execute
      // user-supplied files or rely on an existing file at the export path.
      const child = spawnSync(process.execPath, ["--input-type=module", "-"], {
        input: source,
        encoding: "utf8",
        timeout: 150000,
        env: { ...process.env, FRAMEPICK_QA_PAIRED: "1" },
      });
      if (child.status !== 0) throw Error("Replay failed");
      results = JSON.parse(child.stdout);
      if (results.length !== plans.length) throw Error("Incomplete replay");
    }
  }
  return { generated: plans.length, ms: elapsed(start), results };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    let raw = "";
    process.stdin.setEncoding("utf8");
    for await (const part of process.stdin) raw += part;
    console.log(JSON.stringify(await generate(process.argv[2], JSON.parse(raw))));
  } catch {
    console.error("회귀 테스트 생성 또는 실행에 실패했습니다.");
    process.exitCode = 1;
  }
}
