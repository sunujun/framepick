import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {openSession} from '../../../audit/discovery.mjs';
import {evaluate} from './oracle.mjs';

const read = file => JSON.parse(readFileSync(new URL(file,import.meta.url)));
const tasks = read('./cases.json');
const records = read('./preflight.json');
async function verify(task) {
  for (const v of task.versions) {
    const ref = records.find(row => row.id === task.id && row.version === v.version);
    assert.equal(ref.trace.length, task.steps.length);
    const session = await openSession(v.url, {width: task.width, height: task.height});
    try {
      await session.reset();
      for (const [i, sig] of ref.trace.entries()) {
        const step = task.steps[i];
        const loc = session.page.locator('css=' + step.selector);
        assert.equal(await loc.count(), 1);
        if (step.action === 'press') assert.equal(sig, 'key:' + step.value);
        else assert.equal(await loc.innerText().then(t=>t.trim().length>0) || !!await loc.getAttribute('aria-label'), true);
        const result = await session.step(sig);
        assert.equal(result.errors, 0);
        assert.equal(result.action.sig, sig);
        if (!i) assert.equal(result.expanded > 0, true);
      }
      const result = await evaluate(session.page,task.id);
      assert.deepEqual(result,{defect:ref.defect,evidence:ref.evidence});
      console.log(task.id, v.version.slice(0,7), result);
    } finally { await session.close(); }
  }
}
for (let i=0;i<tasks.length;i+=2) await Promise.all(tasks.slice(i,i+2).map(verify));
