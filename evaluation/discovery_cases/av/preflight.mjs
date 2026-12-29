import {runCase} from '../../functional_reference.mjs';
import {evaluate} from './oracle.mjs';
import {readFile, writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';

const tasks = JSON.parse(await readFile(new URL('cases.json',import.meta.url)));
assert.equal(tasks.length,11);
const rows = [];
for (let i=0; i<tasks.length; i+=2) {
  const batch = await Promise.all(tasks.slice(i,i+2).map(async t => {
    assert.equal(t.category,tasks.indexOf(t)<6?'form':'data');
    const pair = await Promise.all(t.versions.map((v,j)=>runCase(t,v,'av',j,evaluate)));
    assert.deepEqual(pair.map(r=>r.defect),[true,false],JSON.stringify(pair));
    console.log(t.id, pair.map(r=>r.evidence).join(' → '));
    return pair;
  }));
  rows.push(...batch.flat());
}
const dest = new URL('preflight.json',import.meta.url);
if (process.argv.includes('--record')) await writeFile(dest,JSON.stringify(rows,null,2)+'\n',{flag:'wx'});
assert.deepEqual(rows,JSON.parse(await readFile(dest)));
console.log('Verified both builds for all 11 functional cases.');
