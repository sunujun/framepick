import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import dns from "node:dns/promises";
import { once } from "node:events";
import { mkdtemp, readFile, readdir, rm, stat } from "node:fs/promises";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test, before, after } from "node:test";
import { chromium } from "playwright";

import {
  beforeModal,
  finishObjects,
  maskedCapture,
  objectItems,
} from "../audit/objects.mjs";
import { audit } from "../audit/run.mjs";

let browser;
before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
});
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const html = (
  body,
) => `<!doctype html><html lang=en><head><title>Fixture</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,">
<style>body{margin:0;font:18px Arial} iframe{border:0;position:absolute}
main {padding:64px} dialog {width:50%;height:50%;box-sizing:border-box}
dialog::backdrop {background:#262626aa}
button{font:600 16px Arial;border:3px solid black;border-radius:8px;background:rgba(255,0,0,.5)}
</style></head><body>${body}</body></html>`;
const main = `<main><h1>Research notes and case studies</h1>
<p>Recent observations made during field research in the mountains.</p>
<p>Several researchers recorded samples and published daily updates.</p>
<p>View earlier results and compare by date or location.</p>
<label>Search <input value="PRIVATE"></label>
<dialog><h2>Choose a location</h2><button onclick="window.acted=true">Confirm</button></dialog>
</main>`;
const modal = [0.25, 0.25, 0.5, 0.5];
async function directory(t) {
  const dir = await mkdtemp(join(tmpdir(), "fp-objects-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}
async function fixture(t, body = main, frames = {}) {
  const p = await browser.newPage({ viewport: { width: 800, height: 600 } });
  t.after(() => p.close());
  await p.route("**/*", (r) => {
    const hostname = new URL(r.request().url()).hostname;
    const markup = hostname === "top.invalid" ? body : frames[hostname];
    return markup == null
      ? r.abort()
      : r.fulfill({ contentType: "text/html", body: html(markup) });
  });
  await p.goto("https://top.invalid/");
  return p;
}

test("one earlier frame, then an active native dialog, with no click, dismissal or page mutation", async (t) => {
  const p = await fixture(t),
    dir = await directory(t);
  const first = await beforeModal(p);
  assert.ok(first.ref, first.reason);
  assert.deepEqual(await readdir(dir), []);
  await p.evaluate(() => document.querySelector("dialog").showModal());
  const screen = await maskedCapture(p, false, true);
  const info = await finishObjects(p, dir, first, screen, modal);
  assert.equal(info.transition.available, true, info.transition.reason);
  assert.equal(info.transition.reason, "matched");
  assert.equal(info.transition.anchors, info.transition.matched);
  assert.ok(info.transition.matched >= 3 && info.transition.gapMs > 0);
  assert.ok(info.ms >= info.transition.ms && info.transition.ms >= first.ms);
  const file = join(dir, "before.png");
  assert.equal((await stat(file)).mode & 0o777, 0o600);
  assert.deepEqual(await readFile(file), first.raw);
  assert.equal(info.transition.sha, sha(first.raw));
  assert.equal(info.transition.afterSha, sha(screen));
  assert.notEqual(info.transition.sha, info.transition.afterSha);
  assert.ok(info.items.some((i) => i.role === "button" && i.modal));
  assert.ok(!info.items.some((i) => i.role === "input"));
  assert.doesNotMatch(
    JSON.stringify(info),
    /PRIVATE|top.invalid|Choose|Confirm/,
  );
  assert.deepEqual(
    await p.evaluate(() => [
      document.querySelector("dialog").open,
      !!window.acted,
    ]),
    [true, false],
  );
});

for (const [id, reason] of [
  ["none", "no_modal"],
  ["route", "url_changed"],
  ["layout", "layout_changed"],
  ["replaced", "layout_changed"],
  ["warning", "invalid_final"],
  ["unchanged", "unchanged"],
  ["stale", "timing"],
]) {
  test("discard early frame for " + id, async (t) => {
    const p = await fixture(t),
      dir = await directory(t);
    const first = await beforeModal(p);
    assert.ok(first.ref, first.reason);
    if (id === "route")
      await p.evaluate(() =>
        history.replaceState(null, "", "/different?token=PRIVATE"),
      );
    if (id === "layout")
      await p.evaluate(
        () => (document.querySelector("main").style.paddingTop = "220px"),
      );
    if (id === "replaced")
      await p.evaluate(() => {
        const main = document.querySelector("main");
        main.replaceWith(main.cloneNode(true));
      });
    if (id === "stale") first.at -= 16000;
    const info = await finishObjects(
      p,
      dir,
      first,
      first.raw,
      id === "none" ? null : modal,
      id !== "warning",
    );
    assert.equal(info.transition.available, false);
    assert.equal(info.transition.reason, reason);
    assert.deepEqual(await readdir(dir), []);
    assert.doesNotMatch(JSON.stringify(info), /PRIVATE|different|sha|afterSha/);
  });
}

test("do not confuse busy, blank or already blocked pages with earlier content", async (t) => {
  const p = await fixture(t);
  assert.equal((await beforeModal(p, 403)).reason, "response_error");
  await p.evaluate(() => document.querySelector("dialog").showModal());
  const active = await beforeModal(p);
  assert.equal(active.reason, "already_modal");
  assert.ok(!active.raw && !active.ref);
  const busy = await fixture(
    t,
    main + '<div style="position:fixed;inset:0" role="progressbar"></div>',
  );
  assert.equal((await beforeModal(busy)).reason, "obscured");
  const blank = await fixture(t, "<main>Loading…</main>");
  assert.equal((await beforeModal(blank)).reason, "insufficient_content");
});

test("mask populated fields in the document, open roots, and cross-origin frames in both captures", async (t) => {
  const p = await fixture(
    t,
    main +
      `<div id="host"></div>
 <script>document.querySelector("#host").attachShadow({mode:"open"}).innerHTML='<input value="SECRET"><div contenteditable>PRIVATE</div>'</script>
 <iframe src="https://nested.invalid/" style="width:260px;height:72px;left:480px;top:350px"></iframe>`,
    { "nested.invalid": "<textarea>PRIVATE notes</textarea>" },
  );
  const first = await beforeModal(p);
  assert.ok(first.ref, first.reason);
  await p.evaluate(() => {
    document.querySelector("input").value = "different";
    const root = document.querySelector("#host").shadowRoot;
    root.querySelector("input").value = "testing";
    root.querySelector("div").textContent = "changed";
  });
  await p
    .frames()[1]
    .evaluate(() => (document.querySelector("textarea").value = "changed"));
  const second = await maskedCapture(p, false, true);
  assert.deepEqual(sha(first.raw), sha(second));
  await first.ref.dispose();
});

test("DOM labels contain only whitelisted roles, coordinates, presentation, provenance and modal membership", async (t) => {
  const p = await fixture(
    t,
    `<nav><a href="/PRIVATE">PRIVATE link</a></nav>
 <h1>PRIVATE row</h1><ul><li><article><h2>PRIVATE card</h2><button>PRIVATE call</button></article></li></ul>
 <canvas width=40 height=24></canvas>
 <form><input value="PRIVATE"><input type=checkbox></form><div role=PRIVATE>PRIVATE</div>
 <button hidden>PRIVATE</button><button style="position:absolute;top:1200px">PRIVATE</button>
 <button style="opacity:0">PRIVATE</button><label hidden><input type="password"></label>`,
  );
  const items = await objectItems(p);
  assert.deepEqual([...new Set(items.map((i) => i.role))].sort(), [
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
  assert.equal(items.filter((i) => i.role === "button").length, 1);
  assert.deepEqual(
    items.find((i) => i.role === "button").style,
    [16, 3, 8, 0.5, 600],
  );
  assert.ok(
    items.every(
      (i) =>
        !i.modal &&
        i.source === "document" &&
        i.box.every((v) => v >= 0 && v <= 1),
    ),
  );
  for (const item of items)
    assert.deepEqual(Object.keys(item).sort(), [
      "box",
      "modal",
      "role",
      "source",
      "style",
    ]);
  assert.doesNotMatch(JSON.stringify(items), /PRIVATE/);
});

test("nested external frames and shadow controls project to the top viewport only while visible", async (t) => {
  const p = await fixture(
    t,
    '<iframe src="https://one.invalid" style="left:80px;top:60px;width:640px;height:480px"></iframe>',
    {
      "one.invalid":
        '<iframe src="https://two.invalid" style="left:80px;top:60px;width:480px;height:360px"></iframe>',
      "two.invalid": `<input style="position:absolute;box-sizing:border-box;left:40px;top:30px;width:80px;height:60px">
 <div id=host></div><script>document.querySelector("#host").attachShadow({mode:"open"}).innerHTML='<button style="position:absolute;left:160px;top:120px;width:160px;height:120px">PRIVATE</button>'</script>`,
    },
  );
  const items = await objectItems(p, modal);
  const button = items.find((i) => i.role === "button"),
    input = items.find((i) => i.role === "input");
  assert.equal(input.source, "iframe");
  assert.equal(button.source, "shadow");
  assert.ok(button.modal);
  assert.deepEqual(
    button.box.map((v) => Math.round(v * 100)),
    [40, 40, 20, 20],
  );
  assert.deepEqual(
    input.box.map((v) => Math.round(v * 100)),
    [25, 25, 10, 10],
  );
  await p.evaluate(
    () => (document.querySelector("iframe").style.opacity = "0"),
  );
  assert.deepEqual(await objectItems(p), []);
});

test("cap visible proposals and ignore occluded controls", async (t) => {
  const p = await fixture(
    t,
    "<style>button{display:block;float:left;width:36px;height:24px}</style>" +
      "<button>+</button>".repeat(240),
  );
  assert.equal((await objectItems(p)).length, 120);
  await p.evaluate(() => {
    const veil = document.createElement("div");
    veil.style = "position:fixed;inset:0;background:black";
    document.body.append(veil);
  });
  assert.deepEqual(await objectItems(p), []);
});

test("object analysis is opt-in, requires regions and denies the local experiment interface", async () => {
  await assert.rejects(audit({ objects: true }), /영역/);
  await assert.rejects(
    audit({
      objects: true,
      regions: true,
      url: "http://127.0.0.1:4825",
      allowLocal: true,
    }),
    /주소/,
  );
});

test("audit persists a validated delayed modal only when enabled", async (t) => {
  t.mock.method(dns, "lookup", async () => [
    { address: "127.0.0.1", family: 4 },
  ]);
  const hits = [];
  const server = http.createServer((req, res) => {
    hits.push(req.url);
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(
      html(
        main +
          `<script>document.querySelector("button").onclick=()=>fetch("/clicked");setTimeout(()=>document.querySelector("dialog").showModal(),800)</script>`,
      ),
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const options = {
    url: "http://127.0.0.1:" + server.address().port + "/",
    allowLocal: true,
    full: false,
    regions: true,
    expectText: "Choose a location",
  };
  const dir = await directory(t);
  const result = await audit({ ...options, objects: true }, dir);
  const info = result.evidence.objects;
  assert.equal(info.transition.reason, "matched");
  assert.equal(
    info.transition.sha,
    sha(await readFile(join(dir, "before.png"))),
  );
  assert.equal(
    info.transition.afterSha,
    sha(await readFile(join(dir, "screen.png"))),
  );
  assert.ok(info.items.some((i) => i.role === "button" && i.modal));
  const normalDir = await directory(t);
  const normal = await audit(options, normalDir);
  assert.equal(normal.evidence.objects, undefined);
  assert.ok(!(await readdir(normalDir)).includes("before.png"));
  assert.ok(!hits.includes("/clicked"));
});

test("replaced child documents retry only with the entire embed masked", async () => {
  const calls = [];
  const locator = (s) => s;
  const page = {
    frames: () => [{ locator }, { locator }],
    locator,
    screenshot: async (options) => {
      calls.push(options);
      if (calls.length === 1)
        throw new Error(
          "NotAllowedError: Sharing constructed stylesheets in multiple documents is not allowed",
        );
      return Buffer.from("masked");
    },
  };
  let fallback = 0;
  const result = await maskedCapture(page, false, true, () => {
    fallback++;
  });
  assert.equal(result.toString(), "masked");
  assert.equal(fallback, 1);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].mask[0], calls[1].mask[0]);
  assert.match(calls[1].mask[0], /textarea/);
  assert.equal(calls[1].mask[1], "iframe,frame");
  calls.length = 0;
  await assert.rejects(
    maskedCapture(page, true, true),
    /constructed stylesheets/,
  );
  assert.equal(calls.length, 1);
  await assert.rejects(
    maskedCapture({
      ...page,
      screenshot: () => Promise.reject(new Error("capture timeout")),
    }),
    /capture timeout/,
  );
});
