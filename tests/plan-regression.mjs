// Opt-in only. Start the three corresponding demo.py servers before running this suite.
// node tests/plan-regression.mjs [--list | CASE_ID]
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { runCase } from "../evaluation/functional_reference.mjs";

const groups = ["av", "aw", "ax"];
const usage = "node tests/plan-regression.mjs [--list | CASE_ID]";
const requested = process.argv[2];
if (process.argv.length > 3) throw new Error(usage);

// Pin the original development manifest, including the oracles. There is no update mode.
const expectedHash =
  "edf9f66905976f3eee47fb874333d728747ed9e5a4cdbe7f692f470689aa554d";
const digest = createHash("sha256");
const pairs = [];
for (const group of groups) {
  const bundle = new URL(
    "../evaluation/discovery_cases/" + group + "/",
    import.meta.url,
  );
  const files = await Promise.all(
    ["cases.json", "snapshots.json", "oracle.mjs", "preflight.json"].map(
      (name) => readFile(new URL(name, bundle)),
    ),
  );
  for (const content of files) digest.update(content);
  const tasks = JSON.parse(files[0]);
  const baseline = JSON.parse(files[3]);
  assert.equal(baseline.length, 2 * tasks.length, group);
  for (const [i, task] of tasks.entries()) {
    const rows = baseline.slice(2 * i, 2 * i + 2);
    assert.equal(task.versions.length, 2, task.id);
    for (const [j, row] of rows.entries()) {
      assert.equal(row.group, group);
      assert.equal(row.id, task.id);
      assert.equal(row.version, task.versions[j].version);
      assert.equal(row.build, j === 0 ? "before" : "after");
      assert.equal(row.defect, j === 0);
    }
    pairs.push({ group, bundle, task, rows });
  }
}
assert.equal(
  digest.digest("hex"),
  expectedHash,
  "Development benchmark files changed",
);
assert.equal(pairs.length, 33);
assert.equal(new Set(pairs.map((p) => p.task.id)).size, 33);
assert.equal(
  new Set(pairs.flatMap((p) => p.rows.map((r) => r.version))).size,
  66,
);

if (requested === "--list") {
  for (const { group, task } of pairs) console.log(group, task.id, task.title);
} else {
  const selected = requested
    ? pairs.filter((p) => p.task.id === requested)
    : pairs;
  if (!selected.length)
    throw new Error("Unknown case. Run " + usage.split(" [")[0] + " --list");
  for (const { group, bundle, task, rows } of selected) {
    await test(group + "/" + task.id + " · " + task.title, async (t) => {
      const { evaluate } = await import(new URL("oracle.mjs", bundle));
      for (const [j, version] of task.versions.entries()) {
        await t.test(rows[j].build, async () => {
          const actual = await runCase(task, version, group, j, evaluate);
          assert.deepEqual(
            actual,
            rows[j],
            task.id + " " + rows[j].build + " changed",
          );
        });
      }
    });
  }
}
