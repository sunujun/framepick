import assert from "node:assert/strict";
import { test, before, after } from "node:test";
import { chromium } from "playwright";
import { fieldGroups } from "../audit/field-groups.mjs";
import { regions } from "../audit/regions.mjs";

let browser;
before(async () => {
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
});

const head = `<!doctype html><style>
  body { margin:0 }
  input,iframe { position:absolute; border:0; margin:0; box-sizing:border-box }
  iframe { width:300px; height:200px }
  input { width:20px; height:16px }
</style>`;
function frame(x, y, html, css = "") {
  const src = (head + html).replaceAll("&", "&amp;").replaceAll('"', "&quot;");
  return `<iframe style="left:${x}px;top:${y}px;${css}" srcdoc="${src}"></iframe>`;
}
function input(x, y, attrs = "") {
  return `<input style="left:${x}px;top:${y}px" value="private-value" ${attrs}>`;
}
async function fixture(t, html) {
  const page = await browser.newPage({
    viewport: { width: 1000, height: 1000 },
  });
  t.after(() => page.close());
  await page.setContent(head + html);
  return page;
}

test("visible child fields use top-level coordinates and anonymous per-document radio IDs", async (t) => {
  const radios = [45, 90]
    .map((x) => input(x, 104, 'type="radio" name="private-name"'))
    .join("");
  const contents = input(20, 30, 'aria-label="Price private-label"') + radios;
  const page = await fixture(
    t,
    radios + frame(50, 200, contents) + frame(460, 480, contents),
  );
  const standalone = await regions(page);
  const groups = await page.evaluate(fieldGroups);
  assert.equal(groups.items.length, 2);
  const summary = await regions(page, groups);
  assert.equal(summary.frames, 2);
  assert.deepEqual(summary.items, standalone.items);
  assert.equal(groups.items.length, 8);
  assert.doesNotMatch(JSON.stringify({ groups, summary }), /private-|Price/);
  const fields = groups.items
    .filter((i) => i.kind === "input")
    .sort((a, b) => a.box[0] - b.box[0]);
  assert.deepEqual(
    fields.map((i) => i.box),
    [
      [70, 230, 20, 16],
      [480, 510, 20, 16],
    ],
  );
  assert.deepEqual(
    fields.map((i) => i.tags),
    [[6], [6]],
  );
  const ids = [104, 304, 584].map((y) => {
    const pair = groups.items.filter(
      (i) => i.kind === "toggle" && i.box[1] === y,
    );
    assert.equal(pair.length, 2);
    assert(Number.isInteger(pair[0].choiceGroup));
    assert.equal(pair[0].choiceGroup, pair[1].choiceGroup);
    return pair[0].choiceGroup;
  });
  assert.equal(new Set(ids).size, 3);
});

test("hidden frames, covered controls and scrolled-out fields are omitted; visible portions are clipped", async (t) => {
  const field = input(20, 30);
  const page = await fixture(
    t,
    frame(0, 0, field, "opacity:0") +
      frame(330, 0, field, "display:none") +
      frame(0, 1050, field) +
      frame(0, 250, field + input(80, 30) + input(100, 250)) +
      '<div style="position:absolute;left:5px;top:270px;width:55px;height:40px;background:white"></div>' +
      frame(850, 900, field + input(140, 94) + input(220, 30) + input(20, 160)),
  );
  const groups = await page.evaluate(fieldGroups);
  await regions(page, groups);
  assert.deepEqual(
    groups.items.map((i) => i.box).sort((a, b) => a[0] - b[0]),
    [
      [80, 280, 20, 16],
      [870, 930, 20, 16],
      [990, 994, 10, 6],
    ],
  );
});

test("the 96-field cap spans documents and preserves the root inventory", async (t) => {
  const grid = Array.from({ length: 60 }, (_, i) =>
    input((i % 10) * 28, Math.floor(i / 10) * 30),
  ).join("");
  const page = await fixture(t, grid + frame(340, 400, grid));
  const groups = await page.evaluate(fieldGroups);
  const root = structuredClone(groups.items);
  assert.equal(root.length, 60);
  assert.equal(groups.truncated, false);
  await regions(page, groups);
  assert.deepEqual(groups.items.slice(0, 60), root);
  assert.equal(groups.items.length, 96);
  assert.equal(groups.truncated, true);
});

test("nested fields follow inner scrolling and respect clipping and occlusion at the top level", async (t) => {
  const controls =
    input(20, 30) +
    input(20, 250) +
    input(120, 250) +
    input(240, 250) +
    '<section style="height:500px"></section>';
  const page = await fixture(
    t,
    '<section style="position:absolute;left:100px;top:250px;overflow:hidden;width:220px;height:180px">' +
      frame(0, 0, frame(40, 25, controls)) +
      "</section>" +
      '<div style="position:absolute;left:145px;top:365px;width:45px;height:34px;background:white"></div>',
  );
  const inner = page.mainFrame().childFrames()[0].childFrames()[0];
  await inner.evaluate(() => window.scrollTo(0, 150));
  assert.equal(await inner.evaluate(() => scrollY), 150);
  const groups = await page.evaluate(fieldGroups);
  await regions(page, groups);
  assert.deepEqual(
    groups.items.map((i) => i.box),
    [[260, 375, 20, 16]],
  );
});

test("normalization uses each viewport axis, including frame borders and CSS scale", async (t) => {
  const page = await fixture(
    t,
    frame(
      80,
      60,
      input(36, 60),
      "border:4px solid;transform-origin:top left;transform:scale(.5)",
    ),
  );
  await page.setViewportSize({ width: 400, height: 800 });
  const groups = await page.evaluate(fieldGroups);
  await regions(page, groups);
  // (80 + (4 + 36) / 2) / 400, (60 + (4 + 60) / 2) / 800.
  assert.deepEqual(
    groups.items.map((i) => i.box),
    [[250, 115, 25, 10]],
  );
});
