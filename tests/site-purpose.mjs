import test from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { fieldGroups } from "../audit/field-groups.mjs";
import { interactions } from "../audit/interaction.mjs";

async function inspect(t, body, { probe = true, withGuard = true } = {}) {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const ctx = await browser.newContext({
    serviceWorkers: "block",
    acceptDownloads: false,
  });
  const page = await ctx.newPage();
  let paused = false,
    delivered = 0;
  await ctx.route("**/*", (route) => {
    delivered++;
    return route.abort();
  });
  await page.setContent(`<style>aside>div,.pick{height:28px;width:190px;cursor:pointer}h3{height:26px}button{height:20px}</style>
 ${body}
 <script>window.stats={count:0};document.addEventListener("click",e=>{window.stats.count++;fetch("https://example.invalid/").catch(()=>{});if(e.target.matches("h3"))e.target.nextElementSibling.hidden=false;else e.target.setAttribute("aria-selected","true")});</script>`);
  const { targets } = await page.evaluate(fieldGroups, true);
  const trace = { targets };
  await interactions(
    page,
    { items: [] },
    withGuard
      ? {
          pause: () => {
            paused = true;
          },
        }
      : null,
    page.url(),
    probe ? trace : null,
  );
  await page.waitForTimeout(20);
  const count = await page.evaluate(() => window.stats.count);
  assert.equal(delivered, 0);
  assert.equal(paused, withGuard);
  assert.doesNotMatch(
    JSON.stringify(trace.effect ?? {}),
    /private|token|example|https?/i,
  );
  return { trace, count };
}
test("only one disposable selection; no output text and no remote request", async (t) => {
  const { trace, count } = await inspect(
    t,
    "<aside>" + "<div><span>private</span></div>".repeat(4) + "</aside>",
  );
  assert.equal(count, 1);
  assert.equal(trace.effect.selected, true);
  assert.equal(trace.effect.kind, "pointer");
});
test("new panel controls are distinguished from navigation", async (t) => {
  const { trace, count } = await inspect(
    t,
    "<section><h3>Options</h3><div hidden><button>private</button><input></div></section>".repeat(
      3,
    ),
  );
  assert.equal(count, 1);
  assert.equal(trace.effect.panel, true);
  assert.equal(trace.effect.controls, 2);
  assert.equal(trace.effect.links, 0);
});
test("no probe on forms, sensitive actions or modal", async (t) => {
  const html =
    "<aside><div><span>Save</span></div><div><span>Delete</span></div><div><span>Submit</span></div></aside>";
  for (const body of [
    html,
    "<form><aside>" +
      "<div><span>private</span></div>".repeat(3) +
      "</aside></form>",
    "<div aria-modal=true>Confirm</div>" + html.replace("Save", "Option"),
  ]) {
    const { count } = await inspect(t, body);
    assert.equal(count, 0);
  }
});
test("no action on original passive path or without the offline guard", async (t) => {
  const body =
    "<aside>" + "<div><span>private</span></div>".repeat(3) + "</aside>";
  for (const options of [{ probe: false }, { withGuard: false }]) {
    const { count } = await inspect(t, body, options);
    assert.equal(count, 0);
  }
});
