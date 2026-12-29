import test from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {inspect, verdict} from '../audit/journey.mjs';

test('only visible navigation targets, no writes, form submits or secrets', async t=>{
 const browser=await chromium.launch();t.after(()=>browser.close());
 const p=await browser.newPage();
 await p.setContent(`<form><button>Next</button><input type="password" value="secret"></form>
 <button disabled>More</button><button>Delete everything</button><button hidden>Unknown</button>
 <a href="https://other.example/">Leave</a><button>Show filters</button>
 <input type="search" aria-label="Find" value="private value">
 <button>Reset</button><button>Presets</button><button>Remove all</button><button onclick="document.querySelector('dialog').showModal()">Open settings</button>
 <dialog><button>Close</button></dialog>`);
 const seen=await inspect(p);
 assert.deepEqual(seen.controls.map(c=>c.name),['Show filters','Find','Presets','Open settings']);
 assert.doesNotMatch(JSON.stringify(seen),/secret|private value/);
 await p.getByText('Open settings').click();
 const next=await inspect(p);
 assert.equal(next.dialogs,1);assert.ok(next.controls.some(c=>c.name==='Close'));
 assert.equal(verdict({kind:'dialog-open'},[seen,next]).defect,false);
});
test('verify independent focus and overlay conditions and incomplete evidence',()=>{
 const s={focus:'Navigation',dialogs:0,popovers:0,expanded:0,visible:['About']};
 assert.equal(verdict({kind:'focus',target:'Name'},[s]).defect,true);
 assert.equal(verdict({kind:'focus',target:'Navigation'},[s]).defect,false);
 assert.equal(verdict({kind:'visible',target:'About'},[s]).defect,false);
 assert.equal(verdict({kind:'unknown'},[s]).defect,null);
 assert.equal(verdict({kind:'inside-dialog'},[s]).defect,null);
});

test('closing one child should preserve the parent dialog',()=>{
 const base={focus:'',dialogs:0,layers:0,popovers:0,expanded:0,visible:[]};
 const parent={...base,dialogs:1,layers:1};
 const child={...base,dialogs:2,layers:2};
 assert.equal(verdict({kind:'dialog-closed'},[base,parent,child,parent]).defect,false);
 assert.equal(verdict({kind:'inside-dialog'},[base,parent,child,parent]).defect,false);
 assert.equal(verdict({kind:'inside-dialog'},[base,parent,child,base]).defect,true);
 assert.equal(verdict({kind:'inside-dialog'},[base,parent,child,child]).defect,true);
});

test('match the accessible name and role separately, preserving literal labels',()=>{
 const s={focus:'Next',focusRole:'button',dialogs:0,expanded:0,visible:[]};
 assert.equal(verdict({kind:'focus',target:'Next button'},[s]).defect,false);
 assert.equal(verdict({kind:'focus',target:'Next link'},[s]).defect,true);
 assert.equal(verdict({kind:'focus',target:'Next'},[{...s,focus:'Skip next page'}]).defect,true);
 assert.equal(verdict({kind:'focus',target:'Next button'},[{...s,focus:'Next button'}]).defect,false);
});
