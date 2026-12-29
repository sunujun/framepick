import {chromium} from 'playwright';
import {inspect} from '../../../audit/journey.mjs';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {evaluate} from './oracle.mjs';
const tasks=JSON.parse(readFileSync(new URL('./cases.json',import.meta.url)));
const browser=await chromium.launch({headless:true});
const out=[];
try {
 for (const t of tasks) for(const v of t.versions) {
   const p=await browser.newPage({viewport:{width:t.width,height:t.height},isMobile:true,hasTouch:true,locale:'en-US',serviceWorkers:'block',reducedMotion:'reduce'});
   const errors=[];
   p.on('pageerror',err=>errors.push(err.message));
   p.setDefaultTimeout(2800);
   await p.route('**/*',r=>new URL(r.request().url()).origin===new URL(v.url).origin ? r.continue():r.abort());
   await p.goto(v.url,{waitUntil:'domcontentloaded'});
   await p.waitForTimeout(560);
   const trace=[];
   for(const s of t.steps){
     const l=p.locator('css='+s.selector);
     assert.equal(await l.count(),1);
     if (s.action==='click') {
       const idx=await l.evaluate(el=>[...document.querySelectorAll('button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])')].indexOf(el));
       const c=(await inspect(p)).controls.find(c=>c.index===idx);
       assert(c?.onScreen);
       trace.push(JSON.stringify([c.role,c.name,c.order]));
       await l.click();
     } else {
       await p.keyboard.press(s.value);
       trace.push('key:'+s.value);
     }
     await p.waitForTimeout(460);
     if(trace.length===1) assert(await p.locator('#nav-drawer').isVisible());
   }
   assert.deepEqual(errors,[]);
   const result=await evaluate(p,t.id);
   console.log(t.id,v.version.slice(0,7),result);
   out.push({ group:'d',id:t.id,version:v.version,trace,...result });
   await p.close();
 }
} finally { await browser.close(); }
assert.deepEqual(out,JSON.parse(readFileSync(new URL('./preflight.json',import.meta.url))));
