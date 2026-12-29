import test from 'node:test';
import assert from 'node:assert/strict';
import {decide} from '../audit/evidence.mjs';

const frame=(overrides={})=>({
  controls:[],layers:0,dialogs:0,expanded:0,popovers:0,paint:{stops:[]},
  boundary:{},modal:{count:0,inside:false},...overrides
});

test('arriving at content requires more than a menu closing',()=>{
  const rule={kind:'arrival',target:'close'};
  const start=frame(),opened=frame({expanded:1});
  assert.equal(decide(rule,[start,opened,frame({arrived:false})]).defect,true);
  assert.equal(decide(rule,[start,opened,frame({arrived:true})]).defect,false);
  assert.equal(decide(rule,[start,opened,frame({arrived:true,expanded:1})]).defect,true);
  assert.equal(decide(rule,[start,opened,frame()]).defect,null);
});

test('Tab outcome is checked inside the only visible modal surface',()=>{
  const rule={kind:'focus-inside'},start=frame();
  const prior=frame({modal:{count:1,inside:true}});
  for(const inside of [true,false]){
    assert.equal(decide(rule,[start,prior,frame({modal:{count:1,inside}})]).defect,!inside);
  }
  assert.equal(decide(rule,[start,prior,frame({modal:{count:2,inside:true}})]).defect,null);
  assert.equal(decide(rule,[start,frame(),frame()]).defect,null);
});

test('focus compares role, region, visibility and the intermediate path',()=>{
  const target={name:'Prices',role:'link',area:'FOOTER',visible:true,avoid:true};
  const rule={kind:'focus-bound',target:JSON.stringify(target)};
  const stop={...target,front:true,position:4,blocked:false,hidden:false};
  const start=frame({paint:{stops:[stop]}});
  const focus=changes=>frame({action:{name:'Tab'},paint:{focused:{...stop,...changes},stops:[stop]}});
  assert.equal(decide(rule,[start,focus({})]).defect,false);
  for(const bad of [{area:'MAIN'},{role:'button'},{position:5},{front:false}]){
    assert.equal(decide(rule,[start,focus(bad)]).defect,true);
  }
  assert.equal(decide(rule,[start,focus({blocked:true}),focus({})]).defect,true);
  assert.equal(decide(rule,[frame({paint:{stops:[stop,stop]}}),focus({})]).defect,null);
});

test('a previously skipped link can become keyboard accessible on another build',()=>{
  const target={passive:true,name:'Team',area:'ASIDE',role:'link',side:true};
  const rule={kind:'focus-bound',target:JSON.stringify(target)};
  const item={...target,front:true};
  const missing=frame({passive:[item]});
  const accessible=frame({paint:{stops:[{...item,passive:false}]}});
  const tab=focused=>frame({paint:{stops:[],focused},action:{name:'Tab'}});
  assert.equal(decide(rule,[missing,tab(null)]).defect,true);
  assert.equal(decide(rule,[accessible,tab({...item,name:'TEAM'})]).defect,false);
  assert.equal(decide(rule,[accessible,tab({...item,side:false})]).defect,true);
  assert.equal(decide(rule,[frame(),tab(item)]).defect,null);
});

test('a page change alone cannot establish requested controls',()=>{
  const rule={kind:'arrival',target:'filters'};
  const run=arrived=>decide(rule,[frame(),frame({expanded:1}),frame({arrived})]).defect;
  assert.equal(run(null),null);
  assert.equal(run({heading:true,filters:false}),true);
  assert.equal(run({heading:true,filters:true}),false);
  assert.equal(run({heading:false,filters:true}),null);
});
