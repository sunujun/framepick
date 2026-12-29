import { test } from "node:test";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { observe } from "../audit/functional-checks.mjs";
import { extraObservations } from "../audit/review-observations.mjs";

const selector = "button,[role=button],input[type=button]";
async function inspect(page, checks, actions = [], prior) {
  const args = { checks, selector, targets: [], actions, goal: "", prior };
  const out = await page.evaluate(observe, args);
  return page.evaluate(extraObservations, { ...args, out, extended: true });
}

test("visible filter buttons are independent of result cards and unrelated controls", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  await page.setContent(`
    <header><button>Help</button></header>
    <main>
      <section role="toolbar">
        <button data-filter="all">All</button>
        <button data-filter="one" id="one">One</button>
        <input type="button" data-filter="two" value="Two">
        <button>Settings</button>
      </section>
      <div class="cards">
        <article>First<button>Open</button></article>
        <article>Second<button>Open</button></article>
        <article>Third<button>Open</button></article>
        <article>Last<button>Open</button></article>
      </div>
    </main>
    <script>
      document.getElementById("one").onclick = () => {
        document.querySelector('[data-filter="two"]').hidden = true;
      };
    </script>`);
  const checks = [
    { kind: "count", target: "filter buttons", value: "2" },
    { kind: "count", target: "cards", value: "4" },
    { kind: "count", target: "필터 버튼", value: "4" },
  ];
  const before = await inspect(page, checks);
  const actions = [{ op: "click", i: 3, ref: { id: "one", name: "One" } }];
  await page.click("#one");
  const after = await inspect(page, checks, actions, before);
  assert.deepEqual(
    after.results.map((x) => x.pass),
    [true, true, false],
  );
  assert.match(after.results[0].why, /2개/);
  // Removing the original control must not redirect this assertion to Settings.
  await page.locator("#one").evaluate((el) => el.remove());
  const missing = await inspect(page, checks, actions, before);
  assert.equal(missing.results[0].pass, null);
});

test("wrapped peers stay in scope when only one button remains visible", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  await page.setContent(`
    <main>
      <ul>
        <li><button>Active</button></li>
        <li><button>Archived</button></li>
        <li><span role="button">Other</span></li>
      </ul>
      <button>Help</button>
    </main>
    <script>
      document.querySelector("li button").onclick = () => {
        document.querySelector("li:nth-child(2)").hidden = true;
        document.querySelector("li:last-child").style.visibility = "hidden";
      };
    </script>`);
  const checks = [{ kind: "count", target: "buttons", value: "1" }];
  const prior = await inspect(page, checks);
  await page.click("li button");
  const actions = [{ op: "click", i: 1, ref: { name: "Active" } }];
  const after = await inspect(page, checks, actions, prior);
  assert.equal(after.results[0].pass, true);
  await page.click("main > button");
  const unrelated = await inspect(
    page,
    checks,
    [{ op: "click", i: 4, ref: { name: "Help" } }],
    prior,
  );
  assert.equal(unrelated.results[0].pass, null);
});

test("a heading alone cannot stand in for the value it labels", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  const checks = [{ kind: "text", target: "Destination", value: "Montreal" }];
  for (const actual of ["Quebec", "Montreal"]) {
    await page.setContent(
      "<main><div><b>Destination</b><p>" +
        actual +
        "</p></div><p>Montreal</p></main>",
    );
    const { results } = await inspect(page, checks);
    assert.equal(results[0].pass, actual === "Montreal");
  }
});

test("numeric recovery uses the local value in either order and ignores other panels", async (t) => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage();
  const checks = [{ kind: "badge", target: "Open invoices", value: "97" }];
  for (const value of ["48", "97"]) {
    await page.setContent(
      "<div><span>" +
        value +
        "</span><small>Open invoices</small></div><div><span>97</span><small>Pending</small></div>",
    );
    const { results } = await inspect(page, checks);
    assert.equal(results[0].pass, value === "97");
  }
});
