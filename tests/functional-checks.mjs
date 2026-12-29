import test from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {observe} from '../audit/functional-checks.mjs';

test('observations use the DOM, not the requested answer',async()=>{
 const browser=await chromium.launch();
 try{
   const page=await browser.newPage();
   await page.setContent('<input required><button>Cat</button><main><ul class="results"><li>Dog</li><li style="display:none">Cat</li></ul></main>');
   const inspect=async(kind,target,value)=> (await page.evaluate(observe,{
     selector:'input,button',checks:[{kind,target,value}],targets:[1],actions:[{i:2}]
   })).results[0].pass;
   assert.equal(await inspect('count','results','1'),true);
   assert.equal(await inspect('count','results','2'),false);
   assert.equal(await inspect('text','Cat'),false);
   assert.equal(await inspect('text','Dog'),true);
   assert.equal(await inspect('invalid','field'),true);
   await page.locator('li').last().evaluate(e=>{e.hidden=true;e.style.display='block'});
   assert.equal(await inspect('count','results','2'),true);
   await page.fill('input','x');
   assert.equal(await inspect('invalid','field'),false);
   assert.equal(await inspect('value','field','x'),true);
   await page.setContent('<div id="loader" style="position:fixed;inset:0">Loading...</div><p>Content</p>');
   assert.equal(await inspect('count','results','1'),null);
   assert.equal(await inspect('ready',''),false);
   await page.locator('#loader').evaluate(el=>el.remove());
   assert.equal(await inspect('ready',''),true);
 }finally{await browser.close()}
});
