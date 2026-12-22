import assert from "node:assert/strict";
import dns from "node:dns/promises";
import { once } from "node:events";
import { mkdtemp, rm } from "node:fs/promises";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test, before, after } from "node:test";
import { chromium } from "playwright";
import { inspect } from "../audit/checks.mjs";
import { audit } from "../audit/run.mjs";

let browser;
before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
});

const base = `<!doctype html>
<html lang="en"><head><title>Public library</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<style>
 body { margin:0 } h1,h2{width:fit-content}
 .panel { position:fixed; left:25%;top:25%;width:50%;height:50%;background:white }
 .scrim {position:fixed;inset:0;display:grid;place-items:center;background:#0006}
</style></head><body><main>
<h1>Catalog</h1><a href="#titles">Titles</a>
<button style="position:absolute;left:45%;top:45%">Obscured</button>
</main>`;

async function view(t, html, viewport = { width: 1000, height: 700 }) {
  const p = await browser.newPage({ viewport });
  t.after(() => p.close());
  await p.setContent(base + html + "</body></html>");
  return p;
}
async function focus(p) {
  const before = await p.content();
  const ev = (await p.evaluate(inspect)).evidence;
  assert.equal(await p.content(), before);
  return ev.focus;
}

test("native dialog isolates current interaction and leaves modal and focus untouched", async (t) => {
  const p = await view(
    t,
    '<dialog><h2>Save draft?</h2><button>Confirm</button></dialog><script>document.querySelector("dialog").showModal()</script>',
  );
  const f = await focus(p);
  assert.equal(f.reason, "native");
  assert.deepEqual(f.foreground.actions, ["Confirm"]);
  assert.deepEqual(f.foreground.heading, ["Save draft?"]);
  assert.deepEqual(f.background.heading, ["Catalog"]);
  assert.deepEqual(f.background.samples, ["Titles"]);
  assert.doesNotMatch(JSON.stringify(f.foreground), /Public library|Catalog/);
  assert.doesNotMatch(JSON.stringify(f.background), /Save draft|Confirm/);
  assert(
    await p.evaluate(() =>
      document.activeElement.matches("dialog:modal button"),
    ),
  );
});

test("ARIA modal uses viewport-normalized coordinates, clipping a panel at the viewport edge", async (t) => {
  const p = await view(
    t,
    '<section role="alertdialog" aria-modal="true" class="panel" style="left:75%"><h2>Save?</h2><button>Yes</button></section>',
  );
  const f = await focus(p);
  assert.equal(f.reason, "aria");
  assert.deepEqual(f.box, [0.75, 0.25, 0.25, 0.5]);
  assert.deepEqual(f.foreground.actions, ["Yes"]);
  assert.deepEqual(f.background.actions, ["Obscured"]);
});

test("a grid-centered panel inside a fixed scrim is distinct from the scrim", async (t) => {
  const p = await view(
    t,
    '<div class="scrim"><section style="width:50%;height:50%;background:white"><h2>Choose file</h2><button>Browse</button></section></div>',
  );
  const f = await focus(p);
  assert.equal(f.reason, "backdrop");
  assert.deepEqual(f.box, [0.25, 0.25, 0.5, 0.5]);
  assert.deepEqual(f.foreground.actions, ["Browse"]);
  assert.deepEqual(f.background.heading, ["Catalog"]);
  assert.deepEqual(f.background.actions, []);
});

test("a bottom sheet with a sibling backdrop preserves the visible background on mobile", async (t) => {
  const p = await view(
    t,
    '<div class="scrim"></div><section style="position:fixed;bottom:0;width:100%;height:50%;background:white"><h2>Filter</h2><label>City<input></label><button>Apply</button></section>',
    { width: 390, height: 844 },
  );
  const f = await focus(p);
  assert.equal(f.reason, "backdrop");
  assert.deepEqual(f.box, [0, 0.5, 1, 0.5]);
  assert.deepEqual(f.foreground.fields, ["City"]);
  assert.deepEqual(f.foreground.elements, ["text"]);
  assert.deepEqual(f.background.heading, ["Catalog"]);
});

test("inert background remains descriptive and excluded from modal actions", async (t) => {
  const p = await view(
    t,
    '<aside role="dialog" class="panel"><h2>Confirm</h2><button>Continue</button></aside><script>document.querySelector("main").inert=true</script>',
  );
  const f = await focus(p);
  assert.equal(f.reason, "inert");
  assert.deepEqual(f.background.heading, ["Catalog"]);
  assert.deepEqual(f.foreground.actions, ["Continue"]);
});

test("a focused dialog with locked document scroll is separated", async (t) => {
  const p = await view(
    t,
    '<style>html{overflow:hidden}</style><aside role="dialog" class="panel"><h2>Confirm</h2><button id="ok">Continue</button></aside><script>document.querySelector("#ok").focus()</script>',
  );
  assert.equal((await focus(p)).reason, "focus-lock");
});

test("stacked accessible dialogs select the upper surface only", async (t) => {
  const p = await view(
    t,
    '<section class="panel" role="dialog" aria-modal="true"><h2>First</h2><button>Open</button></section><section class="panel" role="alertdialog" aria-modal="true"><h2>Second</h2><button>Delete</button></section>',
  );
  const f = await focus(p);
  assert.deepEqual(f.foreground.actions, ["Delete"]);
  assert.deepEqual(f.foreground.heading, ["Second"]);
});

test("no false layer on a banner, nonblocking dialog, tooltip, hidden or offscreen modal", async (t) => {
  const p = await view(
    t,
    `
 <div role="dialog" style="position:fixed;left:0;bottom:0;width:100%;height:80px"><button>Cookies</button></div>
 <dialog open style="position:absolute;top:50%;height:80px;width:200px"><button>Feedback</button></dialog>
 <aside role="tooltip" class="panel"><button>Hint</button></aside>
 <aside role="dialog" aria-modal="true" class="panel" style="opacity:0"><button>Hidden</button></aside>
 <aside role="dialog" aria-modal="true" class="panel" style="left:100%"><button>Outside</button></aside>
 <div class="panel" hidden><button>Dismissed</button></div>`,
  );
  assert.equal(await focus(p), undefined);
});

test("untrusted input values and option lists stay outside both evidence layers", async (t) => {
  const p = await view(
    t,
    `
 <div role="dialog" aria-modal="true" class="panel">
 <h2>Upload</h2>
 <label id="ref">Region<select><option>private-region</option></select></label>
 <input aria-label="Account" value="private-account">
 <textarea>private-notes</textarea>
 <button aria-labelledby="ref"></button>
 <div contenteditable=true><button>private-edited</button></div>
 </div>
 <script>document.querySelector("main").insertAdjacentHTML("afterbegin",'<label>Token<input value="private-token"></label>')</script>`,
  );
  const f = await focus(p);
  assert.doesNotMatch(JSON.stringify(f), /private-/);
  assert.deepEqual(f.foreground.actions, ["Region"]);
  assert.deepEqual(f.background.fields, ["Token"]);
});

test("audit serializes nested evidence with contact redaction and no extra interactions", async (t) => {
  t.mock.method(dns, "lookup", async () => [
    { address: "127.0.0.1", family: 4 },
  ]);
  const dir = await mkdtemp(join(tmpdir(), "fp-layer-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const hits = [];
  const server = http.createServer((req, res) => {
    hits.push(req.url);
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(
      base +
        `<div class="panel" role="dialog" aria-modal="true"><h2>Share with name@example.org</h2>
     <label>Phone 010-1234-5678<input value="private-data"></label>
     <button onclick="location.href='/clicked'">Accept</button></div></body></html>`,
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const { evidence } = await audit(
    {
      url: "http://127.0.0.1:" + server.address().port + "/",
      allowLocal: true,
      full: false,
    },
    dir,
  );
  assert.deepEqual(evidence.focus.box, [0.25, 0.25, 0.5, 0.5]);
  assert.deepEqual(evidence.focus.foreground.actions, ["Accept"]);
  assert.deepEqual(evidence.focus.background.heading, ["Catalog"]);
  assert.doesNotMatch(
    JSON.stringify(evidence),
    /name@example|010-1234|private-data/,
  );
  assert(!hits.includes("/clicked"));
});

test("custom ARIA toggles in an active modal preserve their type, hiding values", async (t) => {
  const p = await view(
    t,
    '<section class="panel" role="dialog" aria-modal="true"><h2>Settings</h2><button role="switch" aria-checked="true">Private label</button><div role="checkbox" aria-checked="false">Private option</div><button role="radio" aria-checked="true">Hidden value</button><button>Save</button></section>',
  );
  const { foreground } = await focus(p);
  assert.deepEqual(foreground.elements, ["switch", "checkbox", "radio"]);
  assert.deepEqual(foreground.actions, ["Save"]);
  assert.doesNotMatch(JSON.stringify(foreground), /Private|Hidden value/);
});
