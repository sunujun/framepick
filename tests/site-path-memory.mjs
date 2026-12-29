import {test} from "node:test";
import assert from "node:assert/strict";
import {decide} from "../audit/memory.mjs";

const frame=(options={})=>({
  boundary:{busy:false},modal:{count:0},paint:{stops:[]},...options
});
const item=(name,role='link')=>({name,role,front:true,blocked:false,hidden:false});

test("a stated destination is checked only after the exact keys",()=>{
  const rule={kind:"focus-bound",target:JSON.stringify({sequence:["Tab","Tab"],requested:{name:"Library",role:"link",visible:true}})};
  const start=frame({paint:{stops:[item("Home")]}}), moved=frame({action:{sig:"key:Tab"}});
  const end=(name,role)=>frame({action:{sig:"key:Tab"},paint:{focused:item(name,role)}});
  assert.equal(decide(rule,[start,moved,end("Journal")]).defect,true);
  assert.equal(decide(rule,[start,moved,end("Library")]).defect,false);
  assert.equal(decide(rule,[start,moved,end("Library","button")]).defect,true);
  assert.equal(decide(rule,[start,moved,end("Library Card")]).defect,null);
  assert.equal(decide(rule,[start,end("Library")]).defect,null);
  assert.equal(decide(rule,[start,moved,frame({action:{sig:"key:Tab"}})]).defect,null);
});

test("a notice has to be present before Escape, and no click is allowed",()=>{
  const rule={kind:"collapsed",target:"@notice"};
  const initial=frame({notice:{count:1,consent:true}});
  const esc={sig:"key:Escape"};
  const end=frame({notice:{count:0},action:esc});
  assert.equal(decide(rule,[initial,end]).defect,false);
  assert.equal(decide(rule,[initial,{...initial,action:esc}]).defect,true);
  assert.equal(decide(rule,[frame(),end]).defect,null);
  assert.equal(decide(rule,[initial,{...end,action:{type:"click"}}]).defect,null);
});

test("verify a reveal with visible controls before and after",()=>{
  const rule={kind:"expanded",target:JSON.stringify({kind:"link",name:"Library"})};
  const click=stops=>frame({action:{type:"click"},paint:{stops}});
  const dest=item("Library");
  assert.equal(decide(rule,[frame(),click([dest])]).defect,false);
  assert.equal(decide(rule,[frame(),click([])]).defect,true);
  assert.equal(decide(rule,[click([dest]),click([dest])]).defect,null);
  assert.equal(decide(rule,[frame(),click([dest,dest])]).defect,null);
});
