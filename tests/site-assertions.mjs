import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as assertions from '../audit/assertions.mjs';
import {sig} from '../audit/discovery.mjs';

function control(name, role, position, region = 'header', attrs = {}) {
  return {name, role, position, front:true, hidden:false, blocked:false, order:1, binding:'bound',
    scope:{tree:[[region, '']], owner:'', ambiguous:false},
    membership:{active:false, dialog:region === 'dialog'}, ...attrs};
}

function frame(stops, focused = null, action = null, props = {}) {
  const controls = stops.map(c => ({...c, membership:{...c.membership, active:c === focused}}));
  return {controls, action, boundary:{busy:false}, expanded:0, modal:{count:0},
    paint:{stops:controls, focused:controls.find(c => c.membership.active) ?? null},
    assertion:{ready:true, ambiguous:false, layer:controls.some(c => c.membership.dialog), body:!focused},
    ...props};
}

const click = c => ({type:'click', sig:sig(c)});
const press = key => ({type:'press', sig:'key:' + key});
const help = control('Help', 'button', 0);
const open = {name:'Help', role:'button', region:'header', menu:false};
const focus = {test:'focus', region:'header', role:'link', name:'Billing', visible:true};
const billing = control('Billing', 'link', 1);

function judge(expect, frames, keys, opener = null) {
  const kind = {focus:'focus-bound', reveal:'expanded', close:'collapsed', return:'focus-return'}[expect.test];
  const target = JSON.stringify({version:assertions.CONTRACT_VERSION ?? 1, opener, keys, expect});
  const result = assertions.decide({kind, target}, frames);
  assert.equal(result.visual.status, result.defect === null ? 'insufficient' : 'confirmed');
  return result.defect;
}

test('a matching name in the wrong landmark or role cannot pass the focus check', () => {
  const footer = control('Billing', 'link', 2, 'footer');
  const button = control('Billing', 'button', 3);
  const items = [help, billing, footer, button];
  const check = actual => judge(focus, [frame(items), frame(items, actual, press('Tab'))], ['Tab']);
  assert.equal(check(billing), false);
  assert.equal(check(footer), true);
  assert.equal(check(button), true);
});

test('a duplicate destination, different key or incomplete trace is inconclusive', () => {
  const duplicate = control('Billing', 'link', 3);
  const check = (items, key) => judge(focus, [frame(items), frame(items, billing, press(key))], ['Tab']);
  assert.equal(check([help, billing, duplicate], 'Tab'), null);
  assert.equal(check([help, billing], 'Shift+Tab'), null);
  assert.equal(judge(focus, [frame([billing])], ['Tab']), null);
});

test('a visible target must be in front even if it has focus', () => {
  const covered = {...billing, front:false};
  assert.equal(judge(focus, [frame([help, covered]), frame([help, covered], covered, press('Tab'))], ['Tab']), true);
});

test('unstable observations do not count as defects or passes', () => {
  for (const change of [{boundary:{busy:true}}, {assertion:{ready:false}}, {modal:{count:2}}]) {
    const frames = [frame([billing]), frame([billing], billing, press('Tab'), change)];
    assert.equal(judge(focus, frames, ['Tab']), null);
  }
  const moved = frame([billing], billing, press('Tab'));
  moved.paint.focused.membership.active = false;
  assert.equal(judge(focus, [frame([billing]), moved], ['Tab']), null);
});

test('the expected field must appear inside the newly opened dialog', () => {
  const target = {test:'reveal', region:'dialog', role:'input', name:'Email'};
  const email = control('Email', 'input', 1, 'dialog');
  const other = control('Email', 'input', 2, 'main');
  const cancel = control('Cancel', 'button', 3, 'dialog');
  const check = items => judge(target, [frame([help]), frame(items, cancel, click(help))], [], open);
  assert.equal(check([cancel, email]), false);
  assert.equal(check([cancel, other]), true);
  assert.equal(check([cancel, email, {...email, position:4}]), null);
  assert.equal(judge(target, [frame([help, email]), frame([email], email, click(help))], [], open), null);
});

test('the click must use the requested opener and have a unique binding', () => {
  const target = {test:'reveal', region:'dialog', role:'', name:''};
  const inside = control('이름', 'input', 4, 'dialog');
  const check = opener => judge(target, [frame([opener]), frame([inside], inside, click(opener))], [], open);
  assert.equal(check(help), false);
  assert.equal(check({...help, binding:null}), null);
  assert.equal(check(control('Help', 'link', 2)), null);
  assert.equal(check(control('Help', 'button', 3, 'footer')), null);
  assert.equal(check(control('Details', 'button', 4)), null);
});

test('closing a dialog and restoring focus have independent postconditions', () => {
  const cancel = control('취소', 'button', 1, 'dialog');
  const start = frame([help]);
  const dialog = frame([cancel], cancel, click(help));
  const check = (test, last) => judge({test, region:'dialog', role:'', name:''},
    [start, dialog, last], ['Escape'], open);
  const closed = frame([help], null, press('Escape'), {hasTrigger:true, returned:false});
  assert.equal(check('close', closed), false);
  assert.equal(check('return', closed), true);
  assert.equal(check('return', {...closed, hasTrigger:false}), null);
  assert.equal(check('return', frame([help], help, press('Escape'), {hasTrigger:true, returned:true})), false);
  assert.equal(check('close', frame([cancel], cancel, press('Escape'))), true);
});

test('the wrong dialog title never verifies a named reveal', () => {
  const request={test:'reveal',region:'dialog',role:'',name:'',title:'Billing'};
  const after=frame([control('Orders','button',1,'dialog')],null,click(help));
  after.assertion.heading='Shipping';
  assert.equal(judge(request,[frame([help]),after],[],open),null);
  after.assertion.heading='Billing details';
  assert.equal(judge(request,[frame([help]),after],[],open),false);
});

test('correct final state does not compensate for a missed checkpoint', () => {
  const request={test:'return',region:'dialog',role:'',name:'',checkpoint:'Settings'};
  const input=control('Search','input',1,'dialog');
  const steps=[frame([help]),frame([input],input,click(help)),frame([input],input,press('Tab')),
    frame([help],help,press('Escape'),{hasTrigger:true,returned:true})];
  assert.equal(judge(request,steps,['Tab','Escape'],open),null);
});
