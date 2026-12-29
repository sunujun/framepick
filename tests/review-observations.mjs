import { test } from "node:test";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { extraObservations } from "../audit/review-observations.mjs";
test("typed state, literal input label and disappearing results grid", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  await page.setContent(
    '<button disabled>Publish</button><input type=button value="See item"><table><tbody><tr><td>hit</td></tr></tbody></table><ul><li>other</li><li>menu</li></ul><div hidden>Empty results</div>',
  );
  const checks = [
    { kind: "disabled", target: "Publish" },
    { kind: "text", target: "See item" },
    { kind: "count", target: "rows", value: "0" },
    { kind: "text", target: "Empty results" },
  ];
  const inspect = (prior) =>
    page.evaluate(extraObservations, {
      checks,
      goal: "The table should show no rows.",
      selector: "button,input",
      targets: [],
      actions: [],
      prior,
      out: { results: checks.map(() => ({ pass: null })) },
    });
  const before = await inspect(null);
  assert.equal(before.results[0].pass, true);
  assert.equal(before.results[1].pass, true);
  assert.equal((await inspect(before)).results[2].pass, false);
  await page.evaluate(() => {
    document.querySelector("table").hidden = true;
    document.querySelector("div").hidden = false;
    document.querySelector("button").disabled = false;
  });
  const after = await inspect(before);
  assert.equal(after.results[2].pass, true);
  assert.equal(after.results[0].pass, false);
});
