import assert from "node:assert/strict";
import dns from "node:dns/promises";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test, before, after } from "node:test";
import { chromium } from "playwright";
import { regions } from "../audit/regions.mjs";
import { audit } from "../audit/run.mjs";

let browser;
before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
});

const head = `<!doctype html><html lang="en"><head><title>Private page</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:,">
<style>
 html,body { margin:0; padding:0; width:100%; height:100% }
 iframe { position:absolute;border:0 }
 h1,h2 { margin:0; }
 .overlay { position:fixed; inset:0; display:grid; place-items:center; background:#202124cc }
 .panel { width:50%;height:50%;background:white }
</style></head><body>`;
const wrap = (body) => head + body + "</body></html>";
const modal = `<section role="dialog" aria-modal="true" class="overlay">
 <div class="panel">
  <h2>PRIVATE panel</h2>
  <button role="switch" aria-checked="true" aria-label="PRIVATE switch">Enabled</button>
  <label>PRIVATE field<input type="password" value="PRIVATE-secret"></label>
  <button onclick="window.clicked=true">PRIVATE accept</button>
 </div>
</section>`;
async function pageFor(
  t,
  body,
  frame = {},
  viewport = { width: 1000, height: 800 },
) {
  const page = await browser.newPage({ viewport, serviceWorkers: "block" });
  t.after(() => page.close());
  // Force all frame origins into in-memory fixtures, including cross-site iframes.
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    const markup = u.hostname === "top.invalid" ? body : frame[u.hostname];
    return markup === undefined
      ? route.abort()
      : route.fulfill({ contentType: "text/html", body: wrap(markup) });
  });
  await page.goto("https://top.invalid/");
  return page;
}
function normalized(actual, expected) {
  assert.equal(actual.length, 4);
  for (let i = 0; i < 4; i++)
    assert.ok(
      Math.abs(actual[i] - expected[i]) < 1e-6,
      actual + " != " + expected,
    );
}
test("semantic landmarks are separated without retaining user text", async (t) => {
  const p = await pageFor(
    t,
    `<header style="height:80px"><a href="/private">PRIVATE link</a></header>
 <main style="height:560px;width:70%">
  <h1>PRIVATE heading</h1>
  <div role="PRIVATE-role">PRIVATE text</div>
  <label>PRIVATE option<select><option>PRIVATE choice</option></select></label>
  <label>PRIVATE name<input type="text" name="PRIVATE-name" value="PRIVATE input"></label>
  <textarea>PRIVATE textarea</textarea>
  <div contenteditable=true>PRIVATE content</div>
  <button aria-label="PRIVATE accessible name">PRIVATE button</button>
  <div style="display:none"><input type="email"></div>
 </main>
 <aside style="position:absolute;left:70%;top:80px;width:30%;height:560px"><input type="search"/></aside>
 <footer style="height:80px"><a href="#foot">PRIVATE footer</a></footer>
 <aside style="position:absolute;top:100%;height:140px;width:100%"><button>Offscreen</button></aside>`,
  );
  const result = await regions(p);
  assert.deepEqual(result.items.map((i) => i.kind).sort(), [
    "aside",
    "footer",
    "header",
    "main",
  ]);
  assert.equal(result.frames, 0);
  assert.equal(result.shadows, 0);
  assert.doesNotMatch(JSON.stringify(result), /private|option|textarea value/i);
  const main = result.items.find((i) => i.kind === "main");
  normalized(main.box, [0, 0.1, 0.7, 0.7]);
  assert.equal(main.source, "document");
  assert.deepEqual(main.dom.elements, [
    "select",
    "text",
    "textarea",
    "editable",
  ]);
  assert.deepEqual(main.dom.actions, ["action"]);
  assert.deepEqual(main.dom.heading, ["heading"]);
  assert.deepEqual(main.dom.fields, ["label", "label"]);
  assert.deepEqual(result.items.find((i) => i.kind === "aside").dom.elements, [
    "search",
  ]);
  assert(result.items.every((i) => !i.blocking));
});

test("two cross-origin frame levels use top viewport coordinates for the blocking panel only", async (t) => {
  const p = await pageFor(
    t,
    '<iframe src="https://first.invalid/" style="left:100px;top:80px;width:800px;height:640px"></iframe>',
    {
      "first.invalid":
        '<iframe src="https://second.invalid/" style="left:100px;top:80px;width:600px;height:480px"></iframe>',
      "second.invalid": modal,
    },
  );
  assert.equal(
    await p.evaluate(() => document.querySelector("iframe").contentDocument),
    null,
  );
  const result = await regions(p);
  assert.equal(result.frames, 2);
  assert.equal(result.items.filter((r) => r.kind === "frame").length, 2);
  const dlg = result.items.find((r) => r.kind === "dialog");
  assert.equal(dlg.source, "iframe");
  assert(dlg.blocking);
  normalized(dlg.box, [0.35, 0.35, 0.3, 0.3]);
  assert.deepEqual(dlg.dom.elements, ["switch", "password"]);
  assert.deepEqual(dlg.dom.actions, ["action"]);
  assert.doesNotMatch(
    JSON.stringify(result),
    /private|invalid|Enabled|secret/i,
  );
  assert.equal(
    await p
      .frames()
      .find((f) => f.url().includes("second.invalid"))
      .evaluate(() => window.clicked),
    undefined,
  );
});
test("offscreen, obscured and hidden frames do not become visible region evidence", async (t) => {
  const p = await pageFor(
    t,
    `
 <iframe src="https://third.invalid/" style="display:none"></iframe>
 <iframe src="https://third.invalid/" style="opacity:0;left:0;top:0"></iframe>
 <iframe src="https://third.invalid/" style="left:100%;top:0"></iframe>
 <iframe src="https://third.invalid/" style="left:0;top:0;width:300px;height:200px"></iframe>
 <div style="position:absolute;left:0;top:0;width:300px;height:200px;background:black"></div>
 `,
    { "third.invalid": modal },
  );
  const result = await regions(p);
  assert.equal(result.frames, 0);
  assert.deepEqual(result.items, []);
});

test("iframe box clips to overflow boundaries and never exceeds top viewport", async (t) => {
  const p = await pageFor(
    t,
    `<div style="position:absolute;left:600px;top:200px;width:350px;height:400px;overflow:hidden">
 <iframe style="left:20px;top:0;width:600px;height:640px" src="https://third.invalid/"></iframe></div>`,
    {
      "third.invalid":
        '<main style="height:100%"><button>Private</button></main>',
    },
  );
  const result = await regions(p);
  assert.equal(result.frames, 1);
  normalized(
    result.items.find((i) => i.kind === "frame").box,
    [0.62, 0.25, 0.33, 0.5],
  );
  normalized(
    result.items.find((i) => i.kind === "main").box,
    [0.62, 0.25, 0.33, 0.5],
  );
});
test("a fullscreen overlay iframe with an unmarked dialog focuses on the inner panel", async (t) => {
  const p = await pageFor(
    t,
    `<iframe style="position:fixed;inset:0;width:100%;height:100%" src="https://surface.invalid/"></iframe>`,
    { "surface.invalid": modal.replace('aria-modal="true"', "") },
  );
  const result = await regions(p);
  assert.equal(result.frames, 1);
  const d = result.items.find((i) => i.kind === "dialog");
  assert(d.blocking);
  normalized(d.box, [0.25, 0.25, 0.5, 0.5]);
});

test("nested open shadow roots expose roles, closed and hidden roots stay outside evidence", async (t) => {
  const p = await pageFor(
    t,
    `
 <div id="host"></div>
 <div id="secret"></div>
 <div id="hidden" hidden></div>
 <script>
 const root=document.querySelector('#host').attachShadow({mode:"open"});
 root.innerHTML='<div id="child"><h2>PRIVATE</h2></div>';
 const nested=root.querySelector('#child').attachShadow({mode:'open'});
 nested.innerHTML='<section role="dialog" aria-modal="true" style="position:fixed;left:25%;top:25%;width:50%;height:50%;background:white"><button role="switch" aria-checked="true">PRIVATE toggle</button><button>PRIVATE close</button></section>';
 for (const id of ["secret","hidden"]){
 document.getElementById(id).attachShadow({mode:id==="hidden"?"open":"closed"}).innerHTML='<section style="height:140px"><input type="password" value="PRIVATE"><button>PRIVATE</button></section>';
 }
 </script>`,
  );
  const result = await regions(p);
  const d = result.items.find((i) => i.kind === "dialog");
  assert(d.blocking);
  assert.equal(d.source, "shadow");
  assert.deepEqual(d.dom.elements, ["switch"]);
  normalized(d.box, [0.25, 0.25, 0.5, 0.5]);
  assert.doesNotMatch(JSON.stringify(result), /password|PRIVATE/);
  assert(result.shadows >= 1 && result.shadows <= 2);
});

test("a nonmodal role=dialog panel remains visible without blocking the page", async (t) => {
  const p = await pageFor(
    t,
    `<main style="height:80%">Store</main><aside role="dialog" style="position:fixed;bottom:0;height:80px;width:100%"><button>Settings</button></aside>`,
    {},
    { width: 390, height: 844 },
  );
  const result = await regions(p);
  const d = result.items.find((i) => i.kind === "dialog");
  assert.equal(d.source, "document");
  assert.equal(d.blocking, false);
  normalized(d.box, [0, 764 / 844, 1, 80 / 844]);
});

test("bounded evidence keeps a foreground modal before many landmarks", async (t) => {
  const p = await pageFor(
    t,
    modal +
      Array.from(
        { length: 60 },
        (_, i) =>
          '<aside style="position:absolute;z-index:2;left:0;top:' +
          i * 15 +
          'px;width:120px;height:24px"></aside>',
      ).join(""),
  );
  const result = await regions(p);
  assert(result.items.length <= 24);
  assert(result.items[0].blocking);
});
test("detached frames and a never-resolving browser call return bounded partial evidence", async () => {
  const top = {
    evaluate: async () => ({
      shadows: 0,
      items: [
        { kind: "main", box: [0, 0, 1, 1], counts: { PRIVATE: 9, h1: 1 } },
      ],
    }),
  };
  const page = {
    mainFrame: () => top,
    frames: () => [
      top,
      {
        parentFrame: () => top,
        frameElement: async () => {
          throw Error("detached");
        },
      },
      { parentFrame: () => top, frameElement: () => new Promise(() => {}) },
    ],
  };
  const result = await regions(page);
  assert.equal(result.items.length, 1);
  assert.deepEqual(result.items[0].dom.layout, ["in view: h1=1"]);
  assert.equal(result.frames, 0);
  assert(result.ms < 2000);
});
test("real guarded capture preserves masked screenshots and prior evidence", async (t) => {
  t.mock.method(dns, "lookup", async () => [
    { address: "127.0.0.1", family: 4 },
  ]);
  const dir = await mkdtemp(join(tmpdir(), "fp-regions-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const requests = [];
  const server = http.createServer((req, res) => {
    requests.push(req.url);
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    if (req.url.startsWith("/panel")) {
      const value = req.url.endsWith("1") ? "private-one" : "private-two";
      res.end(
        wrap(`<div role="dialog" aria-modal="true" style="height:260px;width:100%">
     <button onclick="location.href='/private-click'">PRIVATE label</button>
     <label>PRIVATE name<input value="${value}"></label></div>`),
      );
      return;
    }
    res.end(
      wrap(`<main><h1>Public title</h1><button>Public button</button></main>
    <iframe style="top:120px;left:0;width:100%;height:300px" src="/panel${req.url.endsWith("1") ? "1" : "2"}"></iframe>
    <div id="host" style="position:absolute;top:470px;height:140px;width:100%"></div>
    <script>document.querySelector('#host').attachShadow({mode:"open"}).innerHTML='<input value="${req.url.endsWith("1") ? "private-one" : "private-two"}">';</script>`),
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  async function go(n) {
    const result = await audit(
      {
        url: "http://127.0.0.1:" + server.address().port + "/" + n,
        allowLocal: true,
        full: false,
        regions: true,
      },
      dir,
    );
    assert.deepEqual(result.evidence.heading, ["Public title"]);
    assert.deepEqual(result.evidence.actions, ["Public button"]);
    assert.equal(result.evidence.regions.frames, 1);
    assert.equal(result.evidence.regions.shadows, 1);
    assert(
      result.evidence.regions.items.some(
        (i) => i.kind === "dialog" && i.source === "iframe" && i.blocking,
      ),
    );
    assert.doesNotMatch(
      JSON.stringify(result.evidence.regions),
      /private|public/i,
    );
    assert.doesNotMatch(JSON.stringify(result), /private-one|private-two/);
    return readFile(join(dir, "screen.png"));
  }
  assert((await go(1)).equals(await go(2)));
  assert(!requests.includes("/private-click"));
});

test("host roles and assigned buttons count once across the composed shadow tree", async (t) => {
  const p = await pageFor(
    t,
    `
 <div role="button" id="host" style="height:48px"></div>
 <div id="assigned" style="height:52px"><button><span>Private text</span></button></div>
 <div id="inner" style="height:55px"><span style="display:inline-block;width:130px">Private label</span></div>
 <script>
 document.querySelector("#host").attachShadow({mode:"open"}).innerHTML='<span>Private text</span>';
 document.querySelector("#assigned").attachShadow({mode:"open"}).innerHTML='<slot></slot>';
 document.querySelector("#inner").attachShadow({mode:"open"}).innerHTML='<button><slot></slot></button>';
 </script>`,
  );
  const r = await regions(p);
  assert.equal(r.shadows, 3);
  for (const h of [48, 52, 55]) {
    const item = r.items.find((i) => Math.round(i.box[3] * 800) === h);
    assert.deepEqual(item.dom.actions, ["action"]);
  }
  assert.doesNotMatch(JSON.stringify(r), /private/i);
});

test("visible controls are prioritized over decorative roots without exposing occluded actions", async (t) => {
  const p = await pageFor(
    t,
    `<script>
 for(let i=0;i<35;i++){
  const d=document.createElement("div");d.style="display:inline-block;width:20px;height:20px";
  document.body.appendChild(d); d.attachShadow({mode:"open"}).innerHTML='<span>.</span>';
 }
 const host=document.createElement("div");host.style="width:160px;height:52px";document.body.appendChild(host);
 host.attachShadow({mode:"open"}).innerHTML='<button style="width:150px;height:40px"><slot></slot></button>';
 host.textContent="Private";
 </script>`,
  );
  const first = await regions(p);
  assert(first.items.some((i) => i.dom.actions.length === 1));
  assert(first.shadows <= 16);
  await p.evaluate(() => {
    const cover = document.createElement("div");
    cover.style = "position:fixed;inset:0;background:white";
    document.body.appendChild(cover);
  });
  assert(!(await regions(p)).items.some((i) => i.dom.actions.length));
});
