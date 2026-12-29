import {runCase} from '../../generalization_reference.mjs';
import {evaluate} from './oracle.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const file=n=>new URL(n+'.json',import.meta.url);
const tasks=JSON.parse(readFileSync(file('cases')));
const results=[];
for (let i=0;i<tasks.length;i+=2) {
 const rows=await Promise.all(tasks.slice(i,i+2).flatMap(t=>t.versions.map((v,j)=>runCase(t,v,'at',j,evaluate).catch(e=>{console.error(t.id,j,e);return null}))));
 for(const r of rows)console.log(r?.id,r?.trace,r?.defect);
 results.push(...rows);
}
assert.deepEqual(results.map(r=>r?.defect),tasks.flatMap(()=>[true,false]));
if(process.argv.includes('--record'))writeFileSync(file('preflight'),JSON.stringify(results,null,2)+'\n',{flag:'wx'});
assert.deepEqual(results,JSON.parse(readFileSync(file('preflight'))));
