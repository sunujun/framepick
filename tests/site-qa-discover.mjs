import test from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {choices} from '../audit/qa-discover.mjs';
test('autonomous choices exclude writes, forms, invisible, disabled, links and ambiguous targets',async t=>{
 const b=await chromium.launch();t.after(()=>b.close());
 const p=await b.newPage();
 await p.setContent(`<form><button aria-label="검색">go</button></form>
 <button aria-label="통합 검색"></button><button aria-label="검색 기록 삭제"></button>
 <button aria-label="메뉴" disabled></button><button aria-label="필터" hidden></button>
 <a href="/foo">Open menu</a><button>Search</button><button>Search</button>
 <input value="secret"><button aria-haspopup="dialog">Publish</button>`);
 const list=await choices(p);
 assert.equal(list.length,1);
 assert.equal(list[0].label,'통합 검색');
 assert.equal(await p.locator('css='+list[0].selector).count(),1);
 assert.ok(!JSON.stringify(list).includes("secret"));
});
