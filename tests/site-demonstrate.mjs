import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { once } from "node:events";
import http from "node:http";
import { PassThrough } from "node:stream";
import { test } from "node:test";
import { collect, demoURL, openDemo } from "../audit/demonstrate.mjs";

async function local(t, respond) {
  const hits = [];
  const server = http.createServer((req, res) => {
    hits.push([req.method, req.url]);
    respond(req, res);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  return { base: "http://127.0.0.1:" + server.address().port, hits };
}
const html = (
  body,
) => `<!doctype html><html lang=en><head><meta charset=utf-8><title>PRIVATE</title>
<link rel=icon href="data:,">
<style>body{margin:60px;} input,button,select,textarea{display:block;padding:6px;margin:8px}</style></head><body>${body}</body></html>`;
async function start(t, body) {
  const { base, hits } = await local(t, (req, res) => {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(html(body));
  });
  const demo = await openDemo(base + "/PRIVATE", { headless: true });
  t.after(() => demo.cancel());
  demo.page.setDefaultTimeout(2600);
  return { demo, page: demo.page, hits };
}
function safe(report) {
  assert.equal(report.mode, "local-demo");
  const json = JSON.stringify(report);
  assert.doesNotMatch(
    json,
    /PRIVATE|127\.0\.0\.1|https?:|password|key(down|up)|username|@|inputValue/i,
  );
  assert.ok(json.length <= 65536 && report.items.length <= 32);
  report.items.forEach((item, i) => {
    assert.equal(item.index, i);
    assert.equal(item.origin, "demo");
    assert.ok(["click", "type", "select", "toggle"].includes(item.event));
    assert.ok(
      item.box.length === 4 &&
        item.box.every((n) => Number.isFinite(n) && n >= 0 && n <= 1),
    );
    assert.equal(item.restored, false);
    for (const [key, value] of Object.entries(item.delta.counts))
      assert.equal(item.after.counts[key] - item.before.counts[key], value);
  });
}
test("only ordinary local HTTP paths on non-reserved ports are accepted", async () => {
  for (const host of ["127.0.0.1", "localhost", "[::1]"])
    assert.equal(
      (await demoURL("http://" + host + ":31981/demo")).pathname,
      "/demo",
    );
  for (const address of [
    "https://127.0.0.1:31981",
    "http://localhost",
    "http://localhost:22",
    "http://127.0.0.1:4699",
    "http://127.0.0.1:4829",
    "http://127.0.0.1:4825",
    "http://localhost:31981/#PRIVATE",
    "http://127.0.0.1:31981/?key=PRIVATE",
    "http://127.0.0.1:31981@external.invalid",
    "http://local.invalid:31981",
    "http://0.0.0.0:31981",
    "http://127.1:31981",
    "http://[::ffff:127.0.0.1]:31981",
    null,
  ]) {
    await assert.rejects(demoURL(address));
  }
});
test("CLI rejects a sensitive URL with empty stdout and fixed diagnostics", () => {
  const run = spawnSync(
    process.execPath,
    ["audit/demonstrate.mjs", "http://example.invalid/PRIVATE"],
    { encoding: "utf8", timeout: 4500 },
  );
  assert.equal(run.status, 1);
  assert.equal(run.stdout, "");
  assert.doesNotMatch(run.stderr, /PRIVATE|invalid|https?:/);
});
test("only trusted completed actions are returned after Enter with no page content", async (t) => {
  const { demo, page } = await start(
    t,
    `
 <nav><button id=button aria-expanded=false>PRIVATE navigation</button> <a href="/PRIVATE-path" hidden>PRIVATE result</a></nav>
 <main><input type=search name="PRIVATE-field" placeholder="PRIVATE prompt"><select><option>A PRIVATE</option><option>B PRIVATE</option></select>
 <input type=checkbox></main>
 <script>document.querySelector("button").addEventListener("click",e=>{e.target.setAttribute("aria-expanded","true"); document.querySelector("a").hidden=false});</script>`,
  );
  const input = new PassThrough(),
    notice = new PassThrough();
  const pending = collect(demo, { input, notice });
  assert.match(notice.read().toString(), /Enter/);
  await page.locator("button").click();
  await page
    .locator("input[type=search]")
    .pressSequentially("PRIVATE-123", { delay: 4 });
  await page.locator("select").focus();
  await page.keyboard.press("b");
  await page.locator("input[type=checkbox]").check();
  input.write("\n");
  const result = await pending;
  assert.ok(page.isClosed());
  safe(result);
  assert.deepEqual(
    result.items.map((i) => i.event),
    ["click", "type", "select", "toggle"],
  );
  assert.deepEqual(
    result.items.map((i) => i.inputType),
    ["button", "search", "select", "checkbox"],
  );
  assert.equal(result.items[0].scope, "nav");
  assert.equal(result.items[0].delta.expanded, 1);
  assert.equal(result.items[0].delta.counts.link, 1);
  assert.equal(result.items[0].delta.revealed, 1);
  assert.ok(result.items.every((i) => i.delta.changed));
});

test("submission, password, email, sensitive-form fields and injected UI events are excluded", async (t) => {
  const { demo, page } = await start(
    t,
    `<form><input type=text><input type=password><button type=button>PRIVATE account</button></form>
 <input type=email><input autocomplete=one-time-code><button type=submit>PRIVATE send</button>
 <input name=harmless type=search><button id=script>PRIVATE synthetic</button>`,
  );
  for (const selector of [
    "input[type=text]",
    "input[type=password]",
    "input[type=email]",
    "input[autocomplete]",
  ])
    await page.locator(selector).fill("PRIVATE");
  await page.locator("form button").click();
  await page.locator("button[type=submit]").click();
  await page.evaluate(() => {
    const field = document.querySelector("input[type=search]");
    field.focus();
    field.value = "PRIVATE forged value";
    for (const event of ["beforeinput", "input", "change"])
      field.dispatchEvent(new Event(event, { bubbles: true }));
    document.querySelector("#script").click();
  });
  const report = await demo.finish();
  safe(report);
  assert.deepEqual(report.items, []);
});

test("a still-focused text edit is committed once, including for ordinary textareas", async (t) => {
  const { demo, page } = await start(t, "<textarea></textarea>");
  await page.locator("textarea").fill("PRIVATE content");
  const report = await demo.finish();
  safe(report);
  assert.deepEqual(
    report.items.map((i) => [i.inputType, i.event]),
    [["textarea", "type"]],
  );
});

test("off-origin fetch, WebSocket, same-origin POST and redirected requests never reach their destinations", async (t) => {
  const other = await local(t, (_, res) => res.end("PRIVATE"));
  const site = await local(t, (req, res) => {
    if (req.url === "/redirect") {
      res.writeHead(302, { location: other.base + "/PRIVATE-bounce" });
      return res.end();
    }
    if (req.url === "/fixture.js") {
      res.writeHead(200, { "Content-Type": "application/javascript" });
      return res.end("window.localReady=true");
    }
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(html('<script src="/fixture.js"></script>'));
  });
  const demo = await openDemo(site.base, { headless: true });
  t.after(() => demo.cancel());
  assert.equal(await demo.page.evaluate(() => window.localReady), true);
  await demo.page.evaluate(async (base) => {
    try {
      new WebSocket(base.replace("http", "ws") + "/PRIVATE-socket");
    } catch {}
    await Promise.allSettled([
      fetch(base + "/PRIVATE"),
      fetch("/redirect"),
      fetch("/PRIVATE-post", { method: "POST", body: "PRIVATE" }),
    ]);
  }, other.base);
  const result = await demo.finish();
  safe(result);
  assert.ok(result.blocked >= 2);
  assert.deepEqual(other.hits, []);
  assert.ok(site.hits.some(([, url]) => url === "/redirect"));
  assert.ok(
    site.hits.every(
      ([method, url]) => method === "GET" && !url.includes("PRIVATE"),
    ),
  );
});

test("cap the action list at 32 items", async (t) => {
  const { page, demo } = await start(t, "<button type=button>PRIVATE</button>");
  const button = page.locator("button");
  for (let i = 0; i < 36; i++) await button.click();
  const result = await demo.finish();
  safe(result);
  assert.equal(result.items.length, 32);
});

for (const reason of ["eof", "timeout", "window", "non-empty line"]) {
  test("cancel without collecting any record on " + reason, async (t) => {
    const { demo, page } = await start(t, "<button type=button>Try</button>");
    await page.locator("button").click();
    const input = new PassThrough(),
      notice = new PassThrough();
    const finish = t.mock.method(demo, "finish");
    const pending = collect(demo, {
      input,
      notice,
      timeout: reason === "timeout" ? 25 : 3000,
    });
    if (reason === "eof") input.end();
    if (reason === "window") await page.close();
    if (reason === "non-empty line") input.write("PRIVATE\n");
    assert.equal(await pending, null);
    assert.equal(finish.mock.callCount(), 0);
    assert.ok(page.isClosed());
    assert.doesNotMatch(notice.read().toString(), /PRIVATE/);
  });
}
