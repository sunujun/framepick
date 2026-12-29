import {test} from "node:test";
import assert from "node:assert/strict";
import {chromium} from "playwright";
import {install,observe,verify} from "../audit/qa-probes.mjs";

async function setup(t, html) {
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage({viewport:{width:620,height:490}});
  await install(page);
  await page.goto("data:text/html;charset=utf-8,"+encodeURIComponent(html));
  return page;
}

test("probes keep field values, labels and URLs private while checking continuity, geometry and clipping",async t=>{
  const p=await setup(t,'<input aria-label="not-for-export" value="not-for-export">');
  const field=p.locator("input");
  await field.focus();
  const before=await observe(p);
  await field.evaluate(e=>e.style.transform="translateY(22px)");
  let after=await observe(p);
  assert.equal(verify("input-stable",before,after).defect,true);
  assert.equal(verify("edit-retained",before,after).defect,false);
  assert.equal(verify("input-visible",before,after).defect,false);
  await field.fill("changed-private");
  await field.evaluate(e=>e.style.transform="translateY(490px)");
  after=await observe(p);
  assert.equal(verify("edit-retained",before,after).defect,true);
  assert.equal(verify("input-visible",before,after).defect,true);
  assert.doesNotMatch(JSON.stringify([before,after]),/not-for-export|changed-private|data:text/);
  assert.equal(verify("unknown",before,after).defect,null);
});

test("dialog identity and exact focus return are independent of dialog count",async t=>{
  const p=await setup(t,`<button onclick="document.querySelector('dialog').showModal()">open</button>
    <button>other</button><dialog aria-label="secret"><input autofocus></dialog><dialog>new</dialog>`);
  const closed=await observe(p);
  await p.locator("button").first().click();
  const before=await observe(p);
  assert.equal(verify("dialog-open",closed,before).defect,false);
  assert.equal(verify("dialog-changed",before,await observe(p)).defect,true);
  await p.evaluate(()=>{const [a,b]=document.querySelectorAll('dialog');a.close();b.showModal()});
  const changed=await observe(p);
  assert.equal(verify("dialog-changed",before,changed).defect,false);
  assert.doesNotMatch(JSON.stringify([before,changed]),/secret/);
  await p.keyboard.press("Escape");
  await p.locator("button").first().focus();
  assert.equal(verify("focus-return",before,await observe(p)).defect,false);
  await p.locator("button").last().focus();
  assert.equal(verify("focus-return",before,await observe(p)).defect,true);
});

test("dominant column items respect scroll clipping instead of visibility of neighbor items", async t=>{
  const p=await setup(t,`<style>main{display:flex;overflow:auto;height:140px;width:300px}
    section{min-width:290px} article{height:80px}</style>
    <main><section>${"<article>a</article>".repeat(8)}</section>
    <section><article>b</article><article>c</article></section></main>`);
  const box=p.locator("main"),before=await observe(p);
  await box.evaluate(e=>{e.scrollTop=400;e.scrollLeft=280});
  const after=await observe(p);
  assert.equal(verify("scroll",before,after).defect,false);
  assert.equal(verify("scroll",before,before).defect,true);
  assert.equal(verify("items-visible",before,after).defect,true);
  await box.evaluate(e=>e.scrollTop=0);
  assert.equal(verify("items-visible",before,await observe(p)).defect,false);
});

test("missing goals and insufficient evidence abstain instead of accepting an unsupported action",async t=>{
  const p=await setup(t,'<p>Example</p>');
  const before=await observe(p),after=await observe(p);
  for(const kind of ["scroll","focus-return","edit-retained","items-visible","input-visible","input-stable","dialog-changed","unsupported"]){
    assert.equal(verify(kind,before,after).defect,null,kind);
  }
});
