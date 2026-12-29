import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { runCase } from '../../generalization_reference.mjs';
import { evaluate } from './oracle.mjs';

const bundle = new URL('.', import.meta.url);
const cases = JSON.parse(await readFile(new URL('cases.json', bundle)));
const rows = [];
for (let i = 0; i < cases.length; i += 2) {
  const results = await Promise.all(cases.slice(i, i + 2).flatMap(task =>
    task.versions.map((version, j) => runCase(task, version, 'as', j, evaluate))));
  for (const row of results) {
    console.log(row.id, row.build, row.evidence);
    assert.equal(row.defect, row.build === 'before', row.id);
    if (row.build === 'after') assert.deepEqual(row.trace, rows.at(-1).trace, row.id);
    rows.push(row);
  }
}
assert.equal(rows.length, 2 * cases.length);
const out = new URL('preflight.json', bundle);
try {
  await writeFile(out, JSON.stringify(rows, null, 2) + '\n', {flag: 'wx'});
} catch (e) {
  if (e.code !== 'EEXIST') throw e;
  assert.deepEqual(rows, JSON.parse(await readFile(out)));
}
console.log('Verified', cases.length, 'paired client-side data changes.');
