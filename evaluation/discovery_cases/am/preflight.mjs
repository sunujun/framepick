// Standalone ground-truth run. No model, agent, route planner, or discovery runtime.
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {chromium} from 'playwright';
import {checkOpen, evaluate} from './oracle.mjs';

const local = name => new URL(name, import.meta.url);
const load = name => JSON.parse(readFileSync(local(name), 'utf8'));
const cases = load('cases.json');
const browser = await chromium.launch();
async function run({id, width, height, steps}, {url, version}) {
  const origin = new URL(url).origin;
  assert.match(origin, /^http:\/\/127\.0\.0\.1:53(?:[67]\d|8[0-3])$/);
  const ctx = await browser.newContext({viewport: {width, height}, locale: 'en-US', reducedMotion: 'reduce',
    hasTouch: width <= 500, isMobile: width <= 500, serviceWorkers: 'block', acceptDownloads: false});
  try {
    await ctx.route('**/*', r => new URL(r.request().url()).origin === origin &&
      r.request().method() === 'GET' ? r.continue() : r.abort());
    await ctx.routeWebSocket('**/*', ws => ws.close());
    const page = await ctx.newPage();
    const trace = [];
    page.on('dialog', d=>d.dismiss());
    page.setDefaultTimeout(4500);
    const response = await page.goto(url, {waitUntil: 'domcontentloaded'});
    assert.equal(response.status(), 200);
    await page.waitForTimeout(580);
    const opening = id === 'tanari-player' ? 1 : steps.length - 1;
    if (!opening) await checkOpen(page,id);
    for (const step of steps) {
      if (step.action === 'click') {
        const button = page.locator(step.selector);
        assert.equal(await button.count(), 1);
        const name = await button.evaluate(el => {
          if (!['BUTTON', 'A'].includes(el.tagName)) throw Error('Unexpected trigger type');
          return (el.getAttribute('aria-label') || el.innerText || el.title).replace(/\s+/g,' ').trim().slice(0,72);
        });
        assert.ok(name);
        const role = await button.evaluate(e=>e.tagName==='A'?'link':'button');
        await button.click();
        trace.push(JSON.stringify([role, name, 1]));
      } else {
        assert.equal(step.action, 'press');
        assert.ok(['Tab', 'Shift+Tab', 'Escape', 'ArrowDown'].includes(step.value));
        await page.keyboard.press(step.value);
        trace.push('key:' + step.value);
      }
      await page.waitForTimeout(475);
      assert.equal(new URL(page.url()).origin, origin);
      if (trace.length === opening) await checkOpen(page, id);
    }
    return {group: 'am', id, version, trace, ...await evaluate(page, id)};
  } finally {
    await ctx.close();
  }
}
const results = [];
try {
  for (let start=0; start<cases.length; start+=2) {
    const pairs = await Promise.all(cases.slice(start,start+2).map(async task=>{
      const pair = await Promise.all(task.versions.map(version => run(task, version)));
      console.log(task.id, pair.map(r => r.defect));
      assert.deepEqual(pair.map(r => r.defect), [true, false]);
      return pair;
    }));
    results.push(...pairs.flat());
  }
} finally {
  await browser.close();
}
assert.equal(results.length, 24);
if (process.argv.includes('--record')) {
  writeFileSync(local('preflight.json'), JSON.stringify(results, null, 2) + '\n', {flag: 'wx'});
}
assert.deepEqual(results, load('preflight.json'));
console.log('Verified 12 defects and 12 matched fixed cases.');
