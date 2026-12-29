import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {openSession, sig, state} from '../../../audit/discovery.mjs';
import {observe, evaluate} from './oracle.mjs';

const read=name=>JSON.parse(readFileSync(new URL(name,import.meta.url)));
const selector='button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])';
const tasks=read('cases.json');
const runs=tasks.flatMap(task=>task.versions.map((version,build)=>async()=>{
  const session=await openSession(version.url,task);
  const key=task.id+' '+version.version.slice(0,7);
  try {
    let frame=await session.reset();
    const page=session.page;
    const trace=[];
    const start=await observe(page,task.id);
    assert.equal(start.opened,false,key);
    for (const [i,step] of task.steps.entries()) {
      const el=page.locator('css='+step.selector);
      assert.equal(await el.count(),1,key);
      let signature;
      if (step.action==='click') {
        const idx=await el.evaluate((e,s)=>[...document.querySelectorAll(s)].indexOf(e),selector);
        const control=(await state(page)).controls.find(c=>c.index===idx);
        assert(control?.onScreen,key+' missing visible target');
        signature=sig(control);
      } else {
        assert.equal(step.action,'press');
        assert(await el.evaluate(e=>e===document.activeElement));
        signature='key:'+step.value;
      }
      frame=await session.step(signature);
      assert.equal(frame.errors,0,key);
      trace.push(frame.action.sig);
      if (i===0 && start.mode!=='open') assert((await observe(page,task.id)).opened,key+' did not open');
      if (['Tab','Shift+Tab'].includes(step.value) && task.steps[i+1]?.value==='Escape') {
        assert((await observe(page,task.id)).focused,key+' focus outside intended navigation link');
      }
    }
    const result=await evaluate(page,task.id);
    console.error(key,result);
    assert.equal(result.defect,!build,key+' unexpected outcome');
    return {group:'ao',id:task.id,version:version.version,trace,build:build?'after':'before',...result};
  } finally { await session.close() }
}));
const observed=[];
for (let i=0;i<runs.length;i+=3) observed.push(...await Promise.all(runs.slice(i,i+3).map(run=>run())));
if (process.argv.includes('--print')) console.log(JSON.stringify(observed,null,2));
else assert.deepEqual(observed,read('preflight.json'));
