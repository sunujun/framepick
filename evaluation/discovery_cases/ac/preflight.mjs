// Offline independent keyboard checks. Never enter text or follow a link.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chromium} from 'playwright';
import {evaluate} from './oracle.mjs';

const load = f => JSON.parse(readFileSync(new URL(f,import.meta.url),'utf8'));
const browser = await chromium.launch();
const results = [];
try {
  for(const {id,width,height,steps,versions} of load('cases.json')) {
    for(const {url,version} of versions) {
      const origin = new URL(url).origin;
      assert.ok(['http://127.0.0.1:5080','http://127.0.0.1:5082','http://127.0.0.1:5084','http://127.0.0.1:5086'].includes(origin));
      const ctx = await browser.newContext({viewport:{width,height},isMobile:false,hasTouch:false,
        locale:'en-US',reducedMotion:'reduce',serviceWorkers:'block',acceptDownloads:false});
      try {
        await ctx.route('**/*',r => new URL(r.request().url()).origin===origin &&
          r.request().method()==='GET' ? r.continue() : r.abort());
        await ctx.routeWebSocket('**/*',ws=>ws.close());
        const page = await ctx.newPage();
        const errors = [], trace = [];
        page.on('pageerror',e=>errors.push(e.message));
        const response = await page.goto(url,{waitUntil:'domcontentloaded'});
        assert.equal(response.status(),200);
        await page.waitForTimeout(560);
        for(const {action,value} of steps) {
          assert.equal(action,'press');
          assert.ok(['Tab','Shift+Tab'].includes(value));
          await page.keyboard.press(value);
          trace.push('key:'+value);
          await page.waitForTimeout(460);
          assert.equal(page.url(),url);
        }
        assert.deepEqual(errors,[]);
        results.push({group:'ac',id,version,trace,...await evaluate(page,id)});
      } finally { await ctx.close(); }
    }
  }
} finally { await browser.close(); }
assert.deepEqual(results.map(r=>r.defect),[true,false,false,false,true,false,false,false]);
assert.deepEqual(results,load('preflight.json'));
console.log('All eight observations matched.');
