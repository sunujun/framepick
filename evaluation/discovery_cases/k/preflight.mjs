import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {openSession} from '../../../audit/discovery.mjs';
import {evaluate} from './oracle.mjs';

const load = file => JSON.parse(readFileSync(new URL(file, import.meta.url)));
const tasks = load('cases.json');
const observed = [];
for (const task of tasks) {
  for (const version of task.versions) {
    const session = await openSession(version.url, {width:task.width, height:task.height});
    try {
      let frame = await session.reset();
      const page = session.page;
      const trace = [];
      assert(!await page.locator('.mobnav-panel').isVisible());
      for (const [i, step] of task.steps.entries()) {
        const element = page.locator('css=' + step.selector);
        assert.equal(await element.count(), 1);
        let signature;
        if (step.action === 'press') {
          if (step.value === 'Escape') {
            const first = page.locator('.mobnav-panel a[href]').first();
            assert(await first.evaluate(el => el === document.activeElement));
          }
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
        if (!i) assert(await page.locator('.mobnav-panel').isVisible());
      }
      const result = await evaluate(page,task.id);
      console.log(task.id,version.version.slice(0,7),result);
      observed.push({group:'k',id:task.id,version:version.version,trace,...result});
    } finally {
      await session.close();
    }
  }
}
assert.deepEqual(observed,load('preflight.json'));
