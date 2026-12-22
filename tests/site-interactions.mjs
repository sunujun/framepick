import assert from "node:assert/strict";
import dns from "node:dns/promises";
import { once } from "node:events";
import { mkdtemp, readdir, rm } from "node:fs/promises";
import http from "node:http";
import net from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { chromium } from "playwright";

import { createGuard, validateTarget } from "../audit/guard.mjs";
import { interactions } from "../audit/interaction.mjs";
import { objectItems } from "../audit/objects.mjs";
import { audit } from "../audit/run.mjs";

let browser;
before(async () => (browser = await chromium.launch()));
after(async () => browser?.close());

const pageUrl = "https://fixture.invalid/PRIVATE-url";
const html = (
  body,
) => `<!doctype html><html lang=en><head><title>Observation</title>
<meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<link rel=icon href="data:,">
<style>
 body{margin:40px;font:18px Arial} button,a,summary,input{padding:7px; margin:6px} a:hover{color:red}
</style></head><body><script>
window.actions=[];
for(const ev of ["click","input","change","submit","reset","drop","auxclick","keydown"]) window.addEventListener(ev,()=>actions.push(ev),true);
</script>${body}</body></html>`;

async function fixture(t, body) {
  const ctx = await browser.newContext({
    serviceWorkers: "block",
    acceptDownloads: false,
    viewport: { width: 1080, height: 740 },
  });
  t.after(() => ctx.close());
  let escaped = 0,
    paused = 0;
  await ctx.route("**/*", (route) => {
    if (route.request().url() === pageUrl && !paused)
      return route.fulfill({ contentType: "text/html", body: html(body) });
    escaped++;
    return route.abort();
  });
  const page = await ctx.newPage();
  await page.goto(pageUrl);
  const objects = { items: await objectItems(page) };
  async function run() {
    const result = await interactions(
      page,
      objects,
      {
        pause() {
          paused++;
        },
      },
      pageUrl,
    );
    assert.equal(result.mode, "offline-observe");
    assert.equal(paused, 1);
    assert.equal(escaped, 0);
    assert.ok(result.ms >= 0 && result.items.length <= 5);
    assert.doesNotMatch(
      JSON.stringify(result),
      /PRIVATE|https?:|fixture|\bpaint\b|password|@/i,
    );
    for (const item of result.items) {
      assert.equal(item.role, objects.items[item.index].role);
      assert.deepEqual(item.box, objects.items[item.index].box);
      assert.deepEqual(Object.keys(item.before.counts).sort(), [
        "button",
        "card",
        "heading",
        "image",
        "input",
        "link",
        "list",
        "navigation",
        "other",
        "toggle",
      ]);
      for (const [k, value] of Object.entries(item.delta.counts))
        assert.equal(value, item.after.counts[k] - item.before.counts[k]);
      assert.equal(item.origin, item.event === "details" ? "replica" : "page");
    }
    assert.equal(page.url(), pageUrl);
    assert.deepEqual(await page.evaluate(() => actions), []);
    return result;
  }
  return { page, run, objects };
}

test("focus and hover observe separate script-driven and CSS effects, with no clicks or requests", async (t) => {
  const { page, run } = await fixture(
    t,
    `
 <header><input id=q type=search value="PRIVATE-input"></header>
 <nav><a href="/topics">Topics</a><button type=button aria-expanded=false>Explore</button></nav>
 <main><p role=tooltip hidden>PRIVATE help</p></main>
 <script>
 const tip=document.querySelector("[role=tooltip]"),b=document.querySelector("button"),q=document.querySelector("input");
 b.addEventListener("focus",()=>{
   b.setAttribute("aria-expanded","true");tip.hidden=false;
   fetch("/PRIVATE-call").catch(()=>{});
 });
 b.addEventListener("blur",()=>{b.setAttribute("aria-expanded","false");tip.hidden=true});
 q.addEventListener("focus",()=>{window.wasOffline=!navigator.onLine});
 </script>`,
  );
  const result = await run();
  assert.equal(result.items.length, 3);
  const q = result.items.find((i) => i.inputType === "search"),
    b = result.items.find((i) => i.inputType === "button"),
    a = result.items.find((i) => i.inputType === "link");
  assert.equal(q.scope, "header");
  assert.equal(q.event, "focus");
  assert.equal(q.delta.focus, 1);
  assert.equal(b.scope, "nav");
  assert.equal(b.event, "focus");
  assert.equal(b.delta.expanded, 1);
  assert.equal(b.delta.counts.other, 1);
  assert.equal(b.delta.revealed, 1);
  assert.equal(a.event, "hover");
  assert.ok(a.delta.changed && a.delta.style && !a.delta.focus);
  assert.ok(result.items.every((i) => i.restored));
  assert.ok(result.blocked >= 1);
  assert.deepEqual(
    await page.evaluate(() => [
      window.wasOffline,
      document.querySelector("[role=tooltip]").hidden,
      q.value,
    ]),
    [true, true, "PRIVATE-input"],
  );
});

test("native details replay uses an offline tag replica and never changes the original disclosure", async (t) => {
  const { page, run } = await fixture(
    t,
    `
 <main><details><summary>PRIVATE detail</summary><nav><a href="/private">PRIVATE link</a><button type=button>PRIVATE action</button></nav></details></main>
 <script>window.toggles=0;document.querySelector("details").addEventListener("toggle",()=>window.toggles++)</script>`,
  );
  const { items } = await run();
  assert.equal(items.length, 1);
  const [item] = items;
  assert.equal(item.event, "details");
  assert.equal(item.scope, "main");
  assert.equal(item.inputType, "summary");
  assert.equal(item.origin, "replica");
  assert.ok(!item.before.expanded && item.after.expanded && item.restored);
  assert.equal(item.delta.counts.link, 1);
  assert.equal(item.delta.counts.button, 1);
  assert.equal(item.delta.counts.navigation, 1);
  assert.equal(item.delta.revealed, 3);
  assert.deepEqual(
    await page.evaluate(() => [
      document.querySelector("details").open,
      toggles,
    ]),
    [false, 0],
  );
});

test("sensitive actions, forms, URL handlers and unsafe details are never selected", async (t) => {
  const { run, page } = await fixture(
    t,
    `<main>
 <a href="mailto:PRIVATE@example.invalid">Contact</a><a href="/checkout">Review</a>
 <a href="/assets" download>File</a><a href="javascript:void(0)">Visit</a>
 <input type=file><input type=text value="PRIVATE"><textarea>PRIVATE</textarea>
 <input type=password><input type=email><button type=submit>Go</button>
 <button>Sign in</button><button aria-label="Accept cookies">OK</button>
 <button>구매</button><button>삭제</button><button disabled>Test</button>
 <button onclick="window.fail=true">Launch</button>
 <button aria-pressed=false>pin</button>
 <section role=dialog><button>Close</button></section>
 <form><input type=password><input type=search><button>Next</button></form>
 <details><summary>Entries</summary><input type=password></details>
 <details name=group><summary>Open</summary><p>PRIVATE</p></details>
 </main>
 <script>window.touched=0;for(const type of ["focusin","pointerover"])document.addEventListener(type,()=>touched++)</script>`,
  );
  assert.deepEqual((await run()).items, []);
  assert.equal(await page.evaluate(() => window.touched), 0);
});

test("a persistent state change stops later actions and is reported as unrestored", async (t) => {
  const { run } = await fixture(
    t,
    `<main>
 <button aria-expanded=false>Expand</button><button type=button>Other</button>
 <script>document.querySelector("button").addEventListener("focus",e=>e.target.setAttribute("aria-expanded","true"))</script></main>`,
  );
  const { items } = await run();
  assert.equal(items.length, 1);
  assert.equal(items[0].delta.expanded, 1);
  assert.equal(items[0].restored, false);
});

test("ignore changed viewport, foreign frame controls, a missing guard and changed address", async (t) => {
  const { page, run, objects } = await fixture(
    t,
    `<button>Explore</button><iframe srcdoc="<button>Entry</button>"></iframe>`,
  );
  assert.ok(objects.items.some((i) => i.source === "iframe"));
  assert.deepEqual(
    (await interactions(page, objects, null, pageUrl)).items,
    [],
  );
  assert.deepEqual(
    (
      await interactions(
        page,
        objects,
        {
          pause() {
            throw Error();
          },
        },
        pageUrl + "/elsewhere",
      )
    ).items,
    [],
  );
  assert.ok(await page.evaluate(() => navigator.onLine));
  await page.evaluate(() => (document.body.style.margin = "140px"));
  assert.deepEqual((await run()).items, []);
});

test("open shadow root controls are observed and the action budget is bounded", async (t) => {
  const { run, objects } = await fixture(
    t,
    `<div id=host></div><script>
 document.querySelector("#host").attachShadow({mode:"open"}).innerHTML='<input type=search value=PRIVATE>';
 </script><footer>${"<button type=button>Read</button>".repeat(10)}</footer>`,
  );
  const { items } = await run();
  assert.equal(items.length, 5);
  assert.equal(items[0].inputType, "search");
  assert.equal(objects.items[items[0].index].source, "shadow");
  assert.ok(items[0].after.focus);
  assert.ok(
    items.slice(1).every((i) => i.event === "hover" && i.scope === "footer"),
  );
});

test("pause cuts existing proxy connections, rejects new ones and 4829 is always excluded", async (t) => {
  await assert.rejects(
    validateTarget("http://127.0.0.1:4829", { allowLocal: true }),
    /주소/,
  );
  await assert.rejects(
    validateTarget("http://127.0.0.1:4831", { allowLocal: true }),
    /주소/,
  );
  const guard = await createGuard("http://127.0.0.1:31234/", {
    allowLocal: true,
  });
  t.after(() => guard.close());
  const port = Number(new URL(guard.proxy).port);
  const connect = () => net.createConnection({ port, host: "127.0.0.1" });
  const first = connect();
  await once(first, "connect");
  const ended = once(first, "close");
  guard.pause();
  await ended;
  const second = connect();
  await once(second, "close");
  guard.resume();
  const third = connect();
  await once(third, "connect");
  assert.equal(third.destroyed, false);
  third.destroy();
});

test("audit saves the keyboard snapshot separately and rejects outbound calls after capture", async (t) => {
  t.mock.method(dns, "lookup", async () => [
    { address: "127.0.0.1", family: 4 },
  ]);
  const dir = await mkdtemp(join(tmpdir(), "fp-interaction-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const hits = [];
  const server = http.createServer((req, res) => {
    hits.push(req.url);
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(
      html(`<main>
 <h1>Collection</h1><p>Find more items in the catalog below.</p>
 <p>Choose a category or explore the public collection.</p>
 <button id=category type=button aria-expanded=false>Category</button>
 <a href="/examples">Examples</a><input type=search>
 <div id=list hidden><a href="/other">Other</a></div>
 <script>
 const b=document.querySelector("#category"),panel=document.querySelector("#list");
 b.addEventListener("focus",()=>{
   if(!navigator.onLine){
     b.setAttribute("aria-expanded","true");panel.hidden=false;
     fetch("/PRIVATE-query").catch(()=>{});
   }
 });
 b.addEventListener("blur",()=>{b.setAttribute("aria-expanded","false");panel.hidden=true});
 document.addEventListener("click",()=>fetch("/clicked"));
 </script></main>`),
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const target = {
    url: "http://127.0.0.1:" + server.address().port + "/",
    allowLocal: true,
    full: false,
    regions: true,
    objects: true,
  };
  const normal = await audit(target, dir);
  assert.equal(normal.evidence.interactions, undefined);
  const result = await audit({ ...target, interactions: true }, dir);
  assert.deepEqual(result.keyboard, normal.keyboard);
  assert.deepEqual(result.console, normal.console);
  assert.deepEqual(result.failures, normal.failures);
  assert.deepEqual(
    result.evidence.objects.items,
    normal.evidence.objects.items,
  );
  assert.ok(
    result.evidence.interactions.items.some(
      (i) => i.delta.expanded === 1 && i.delta.counts.link === 1,
    ),
  );
  assert.ok(result.evidence.interactions.blocked >= 1);
  assert.doesNotMatch(
    JSON.stringify(result.evidence.interactions),
    /PRIVATE|https?:/,
  );
  assert.ok(!hits.includes("/PRIVATE-query") && !hits.includes("/clicked"));
  assert.ok((await readdir(dir)).includes("screen.png"));
});
