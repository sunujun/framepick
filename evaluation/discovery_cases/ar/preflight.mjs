// Run the reference path in a new guarded context for each immutable build.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {runCase} from '../../generalization_reference.mjs';
import {evaluate} from './oracle.mjs';

const url = name => new URL(name,import.meta.url);
const tasks = JSON.parse(readFileSync(url('cases.json')));
const rows = [];
for (let i=0;i<tasks.length;i+=2) {
  const observed=await Promise.all(tasks.slice(i,i+2).flatMap(t=>
    t.versions.map((v,j)=>runCase(t,v,'ar',j,evaluate))));
  for (const row of observed) {
    console.log(row.id,row.build,row.defect,row.evidence);
    assert.equal(row.defect,row.build==='before',row.id);
  }
  rows.push(...observed);
}
assert.equal(rows.length,22);
if (process.argv.includes('--record')) {
  writeFileSync(url('preflight.json'),JSON.stringify(rows,null,2)+'\n',{flag:'wx'});
}
assert.deepEqual(rows,JSON.parse(readFileSync(url('preflight.json'))));
