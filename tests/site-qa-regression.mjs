import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const custom = {
  mode: "custom",
  plans: [{ scenario: "local", kind: "dialog-open" }],
  config: {
    url: "http://127.0.0.1:3000/private",
    goal: "private goal",
    viewport: "mobile",
    steps: [
      { action: "click", selector: '[aria-label="타입"]' },
      { action: "fill", selector: "#field", value: "secret input" },
    ],
    checks: [{ kind: "value", selector: "#field", value: "private expected" }],
  },
};

test("generation keeps private fields out of source and skips automatic custom replay", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "framepick-replay-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const result = spawnSync(process.execPath, ["audit/qa-regression.mjs", dir], {
    input: JSON.stringify(custom),
    encoding: "utf8",
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.generated, 1);
  assert.deepEqual(report.results, []);
  assert.ok(report.ms > 0);
  const file = join(dir, "regression.mjs"),
    text = await readFile(file, "utf8");
  assert.doesNotMatch(text, /127\.0\.0\.1|private|secret input|checks|oracle/);
  assert.match(text, /FRAMEPICK_QA_FILL_2/);
  assert.match(text, /FRAMEPICK_QA_URL/);
  assert.match(text, /assert\.equal/);
  assert.match(text, /node:test/);
  const check = spawnSync(process.execPath, ["--check", file]);
  assert.equal(check.status, 0);
});

test("only safe workflows and known probe names reach the generated tests", async () => {
  const { sourceFor } = await import("../audit/qa-regression.mjs");
  const plan = { scenario: "search-shift", kind: "input-stable" };
  const fold = { mode: "fold", plans: [plan, plan], config: null };
  const spec = sourceFor(fold);
  assert.equal(spec.plans.length, 1);
  assert.match(spec.source, /input-stable/);
  assert.doesNotMatch(spec.source, /oracle|truth|checks|c9a4620/);
  for (const arg of [
    { ...fold, plans: [{ ...plan, kind: "unknown" }] },
    { ...fold, plans: [{ ...plan, scenario: "bad' code" }] },
    {
      ...custom,
      config: { ...custom.config, steps: [{ action: "evaluate", selector: "script" }] },
    },
    {
      ...custom,
      config: {
        ...custom.config,
        steps: [{ action: "press", selector: "input", value: "Arbitrary" }],
      },
    },
  ])
    assert.throws(() => sourceFor(arg));
});

test("paired replay separates missing evidence and infrastructure errors from assertion failures", async () => {
  const { paired } = await import("../audit/qa-regression.mjs");
  const plans = [
    { scenario: "search-shift", kind: "input-stable" },
    { scenario: "focus-return", kind: "focus-return" },
  ];
  const outcomes = [true, false, null, "timeout"];
  const pool = {
    async measure() {
      const value = outcomes.shift();
      if (value === "timeout") throw Error("Cannot open");
      return { defect: value };
    },
  };
  const results = await paired(pool, plans, (result) => {
    if (result.defect === null) throw new Error("unavailable");
    assert.equal(result.defect, false);
  });
  assert.deepEqual(
    results.map((r) => [r.before, r.after]),
    [
      ["fail", "pass"],
      ["error", "error"],
    ],
  );
  assert.ok(results.every((r) => r.before_ms >= 0 && r.after_ms >= 0));
});

test("generated cases keep secrets in selectors out of exported source", async () => {
  const { sourceFor } = await import("../audit/qa-regression.mjs");
  const steps = [
    { action: "click", selector: 'button[data-token="private key"]' },
    { action: "fill", selector: 'input[value="sensitive value"]', value: "sensitive value" },
    { action: "click", selector: 'a[href="http://localhost:3000/p?secret=private"]' },
  ];
  const { source } = sourceFor({ ...custom, config: { ...custom.config, steps } });
  assert.doesNotMatch(source, /private|sensitive|http:\/\//);
  assert.match(source, /FRAMEPICK_QA_SELECTOR_1/);
});

test("manual generated test opens a real dialog from a local page while preventing writes", async (t) => {
  const { createServer } = await import("node:http");
  const { execFile } = await import("node:child_process");
  const { promisify } = await import("node:util");
  const { once } = await import("node:events");
  const { writeFile } = await import("node:fs/promises");
  const { sourceFor } = await import("../audit/qa-regression.mjs");
  const dir = await mkdtemp(join(tmpdir(), "framepick-generated-"));
  const methods = [];
  const server = createServer((req, res) => {
    methods.push(req.method);
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(
      "<button onclick=\"document.querySelector('dialog').showModal();fetch('/save',{method:'POST'}).catch(()=>{})\">Open</button><dialog><input id=\"field\"></dialog>",
    );
  }).listen(0, "127.0.0.1");
  t.after(async () => {
    server.close();
    await rm(dir, { recursive: true, force: true });
  });
  await once(server, "listening");
  const steps = [{ action: "click", selector: "button" }, custom.config.steps[1]];
  const { source } = sourceFor({ ...custom, config: { ...custom.config, steps } });
  const path = join(dir, "regression.mjs");
  await writeFile(path, source);
  const env = {
    ...process.env,
    FRAMEPICK_QA_URL: "http://127.0.0.1:" + server.address().port + "/",
    FRAMEPICK_QA_FILL_2: "local example",
  };
  delete env.NODE_TEST_CONTEXT;
  const { stdout } = await promisify(execFile)(process.execPath, ["--test", path], {
    env,
    timeout: 25000,
  });
  assert.match(stdout, /ok 1 - local · dialog-open/);
  assert.ok(methods.includes("GET"));
  assert.ok(!methods.includes("POST"));
});
