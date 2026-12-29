import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {openSession} from '../../../audit/discovery.mjs';
import {evaluate} from './oracle.mjs';

const load = file => JSON.parse(readFileSync(new URL(file, import.meta.url)));
const tasks = load('cases.json');
const observed = [];
for (const task of tasks) for (const version of task.versions) {
  const session = await openSession(version.url, {width:task.width, height:task.height});
  try {
    let frame = await session.reset();
    const trace = [];
    const page = session.page;
    const panel = page.locator(task.id.startsWith('career-') ? '#mobileMenu a[href]' : '#nav-menu a[href]');
    const opened = () => panel.first().evaluate(el => {
      const rect = el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2));
    });
    assert.equal(await opened(),false);
    for (const [i, step] of task.steps.entries()) {
      const element = page.locator('css=' + step.selector);
      assert.equal(await element.count(), 1);
      let signature;
      if (step.action === 'press') {
        assert(await element.evaluate(el=>el===document.activeElement));
        signature = 'key:' + step.value;
      } else {
        const name = await element.evaluate(el =>
          (el.getAttribute('aria-label') || el.innerText).replace(/\s+/g, ' ').trim());
        const choices = frame.controls.filter(c => c.name === name && c.onScreen);
        assert.equal(choices.length, 1, 'No unique visible control for '+name);
        const [control] = choices;
        signature = JSON.stringify([control.role,control.name,control.order]);
      }
      frame = await session.step(signature);
      assert.equal(frame.errors,0);
      trace.push(frame.action.sig);
      if (!i) assert(await opened());
    }
    const result = await evaluate(page,task.id);
    console.log(task.id,version.version.slice(0,7),result);
    observed.push({group:'ab',id:task.id,version:version.version,trace,...result});
  } finally {
    await session.close();
  }
}
assert.deepEqual(observed.map(o=>o.defect),[true,false,false,false,true,false,false,false]);
assert.deepEqual(observed,load('preflight.json'));
