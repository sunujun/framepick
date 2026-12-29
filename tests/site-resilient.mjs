import assert from 'node:assert/strict';
import test from 'node:test';
import {sig} from '../audit/discovery.mjs';
import {decide,identifyGroups,rebind} from '../audit/resilient.mjs';

function links(labels,paths){
  const controls=labels.map((name,i)=>({name,role:'link',order:i+1,total:1,onScreen:true}));
  identifyGroups(controls,paths.map(path=>({parent:2,area:'NAV',path})));
  return controls;
}

test('label edits require corroboration and cannot hide a change of destination',()=>{
  const paths=['/books','/store','/photos'];
  const previous=links(['Books','Shop All','Photos'],paths)[1];
  const fresh=links(['Books','Shop','Photos'],paths);
  assert.equal(rebind(fresh,sig(previous),previous.destination),sig(fresh[1]));
  assert.equal(rebind(fresh,sig(previous),previous.anchor),sig(fresh[1]));
  const changed=links(['Books','Shop','Photos'],['/books','/wrong','/photos']);
  assert.throws(()=>rebind(changed,sig(previous),previous.destination));
  assert.throws(()=>rebind(fresh.slice(0,1),sig(previous),previous.anchor));
  const duplicated=links(['Books','Shop','Photos','Shop All'],[...paths,'/store']);
  assert.throws(()=>rebind(duplicated,sig(previous),previous.anchor));
  assert.throws(()=>rebind(duplicated,sig(previous),previous.destination));
});

test('a reused button identifier cannot authorize an unrelated action',()=>{
  const menu={role:'button',order:1,name:'Toggle menu',stable:'a',total:1};
  const updated={...menu,name:'Open menu'};
  assert.equal(rebind([updated],sig(menu),'a'),sig(updated));
  assert.throws(()=>rebind([{...menu,name:'Open calendar'}],sig(menu),'a'));
  assert.throws(()=>rebind([menu,updated],sig(menu),'a'));
  assert.throws(()=>rebind([{...menu,total:2}],sig(menu),null));
});

test('replay checks the actual starting focus and does not keep seeking a passing outcome',()=>{
  const start={name:'Home',role:'link',area:'MAIN'};
  const dest={...start,name:'Profile'};
  const rule={kind:'focus-bound',target:JSON.stringify({...dest,source:start,sequence:['Tab','Shift+Tab']})};
  const frame=(name,focused)=>({paint:{focused,stops:[start,dest]},action:{name}});
  const first=frame(null,null);
  const route=(before,after)=>[first,frame('Tab',before),frame('Shift+Tab',after)];
  assert.equal(decide(rule,route(start,dest)).defect,false);
  assert.equal(decide(rule,route(start,null)).defect,true);
  assert.equal(decide(rule,route(dest,dest)).defect,null);
  assert.equal(decide(rule,[first,frame('Tab',start),frame('Tab',dest)]).defect,null);
});

test('Escape checks an initially visible unique panel with no click obligation',()=>{
  const at=(count,name)=>({modal:{count},action:{type:'press',name}});
  const run=end=>decide({kind:'collapsed'},[at(1),at(1,'Tab'),at(end,'Escape')]).defect;
  assert.equal(run(0),false);
  assert.equal(run(1),true);
  assert.equal(run(2),null);
});

test('a specific multi-word label may survive a rewritten accessible name, ambiguity is held',()=>{
  const target={name:'Issue 4 · Mountain Rescue',role:'button',area:'MAIN',phrase:'mountain rescue',sequence:['Shift+Tab']};
  const rule={kind:'focus-bound',target:JSON.stringify(target)};
  const item={name:'Read Mountain Rescue',role:'button',area:'MAIN',position:2,front:true};
  const start=stops=>({paint:{stops}});
  const action={action:{name:'Shift+Tab'},paint:{focused:item}};
  assert.equal(decide(rule,[start([item]),action]).defect,false);
  assert.equal(decide(rule,[start([item,{...item,position:3}]),action]).defect,null);
  assert.equal(decide(rule,[start([{...item,role:'link'}]),action]).defect,null);
});
