// Check the user journey only through Framepick's real inventory of allowed controls.
import {openSession, sig, state} from '../../../audit/discovery.mjs';
import {readFile, writeFile} from 'node:fs/promises';
import {evaluate} from './oracle.mjs';

const selector='button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])';
const group='aa';
const tasks=JSON.parse(await readFile(new URL('./cases.json',import.meta.url)));
const cases=[];
for (const task of tasks) for (const v of task.versions) cases.push(async () => {
  const env=await openSession(v.url, task);
  try {
    await env.reset();
    const trace=[];
    for (const step of task.steps) {
      let value;
      if (step.action === 'press') value='key:'+step.value;
      else if (step.action === 'click') {
        const target=env.page.locator('css='+step.selector);
        const idx=await target.evaluate((e,s)=>[...document.querySelectorAll(s)].indexOf(e),selector);
        const snapshot=await state(env.page);
        const targetControl=snapshot.controls.find(c=>c.index===idx);
        if (!targetControl) throw Error('Not an allowed control');
        value=sig(targetControl);
      } else throw Error('Unexpected action');
      const current=await env.step(value);
      trace.push(current.action.sig);
      if (trace.length===1 && (await env.page.locator('#authGate').isVisible() ||
        await env.page.locator('#settingsModal').isVisible())) throw Error('Guest access failed');
      if (trace.length===2 && !await env.page.locator('#settingsModal').isVisible()) {
        throw Error('Missing intermediate dialog');
      }
    }
    const result=await evaluate(env.page,task.id);
    if (typeof result.defect!=='boolean'||!result.evidence) throw Error('Inconclusive verdict');
    return {group,id:task.id,version:v.version,trace,...result};
  } finally { await env.close(); }
});
const output=[];
for (let i=0;i<cases.length;i+=3) output.push(...await Promise.all(cases.slice(i,i+3).map(fn=>fn())));
if (JSON.stringify(output.map(t=>t.defect)) !== '[true,false,false,false]') throw Error('Unexpected outcome');
const path=new URL('../../../artifacts/discovery/aa/preflight.json',import.meta.url);
const text=JSON.stringify(output,null,2);
const old=await readFile(path,'utf8').catch(e=>{ if(e.code!=='ENOENT')throw e; });
if (old!==undefined && old!==text) throw Error('Reference changed');
if (old===undefined) await writeFile(path,text,{flag:'wx'});
console.log('Verified', output.length, 'scenarios');
