import assert from 'node:assert/strict';
import {test} from 'node:test';
import {chromium} from 'playwright';
import {menuState, menuVerdict} from '../audit/discovery-menu.mjs';

test('Escape restores the immediate owner and keeps its parent open', async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.setContent(`
      <div role="menubar">
        <button role="menuitem" aria-haspopup="true">View</button>
        <div role="menu" hidden>
          <button role="menuitem">Overview</button>
          <button role="menuitem" aria-controls="child" aria-haspopup="menu">Edit</button>
          <button role="menuitem">Edit</button>
        </div>
      </div>
      <div id="child" role="menu" hidden>
        <button role="menuitem">Layers</button>
      </div>`);
    const state = () => page.evaluate(menuState);
    const focus = i => page.locator('[role=menuitem]').nth(i).focus();
    const hide = (i, value) => page.locator('[role=menu]').nth(i).evaluate((e,v) => e.hidden=v, value);
    const verdict = (before, after, key='Escape') =>
      menuVerdict([{menu:before},{menu:after,action:{type:'press',name:key}}]).defect;
    await focus(0);
    const closed = await state();
    assert.equal(closed.popup, true);
    assert.equal(closed.open, false);
    assert.equal(closed.depth, 0);
    await hide(0,false);
    const trigger = await state();
    assert.equal(verdict(trigger, closed), false);
    await focus(1);
    const root = await state();
    assert.deepEqual(root.items.map(it => it.popup), [false,true,false]);
    assert.equal(root.owner,'View');
    assert.equal(verdict(root, closed), false);
    assert.equal(verdict(root, root), true);
    assert.equal(verdict(root,closed,'ArrowDown'), null);
    assert.equal(verdict(closed,closed), null);
    await focus(2);
    const inner = await state();
    await hide(1,false);
    await focus(4);
    const nested = await state();
    assert.equal(nested.depth,2);
    assert.equal(nested.owner,'Edit');
    assert.equal(verdict(nested,inner),false);
    assert.equal(verdict(nested,closed),true);
    assert.equal(verdict(nested,nested),true);
    await hide(1,true);
    await focus(3);
    const wrong = await state();
    assert.equal(wrong.focus,inner.focus);
    assert.equal(verdict(nested,wrong),true);
    await page.setContent('<p>Plain content</p>');
    const empty = await state();
    assert.equal(empty.depth,0);
    assert.deepEqual(empty.items,[]);
    assert.equal(verdict(empty,empty),null);
  } finally {
    await browser.close();
  }
});
