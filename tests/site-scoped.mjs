import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bind,rebind,decide} from '../audit/scoped.mjs';
import {sig} from '../audit/discovery.mjs';

function control(name,part,owner='',title=''){
  return {name,role:'button',scope:{tree:[[part,'']],owner,title},order:1};
}
test('replay follows title and matching landmarks across copy change and reordering',()=>{
  const a=control('Open Draft','header');
  bind([a]);
  const b=control('Open','header','','Open Draft (D)');
  const peers=[control('Open Draft','footer'),b,control('Profile','header')];
  bind(peers);
  assert.equal(rebind(peers,sig(a),a.binding),sig(b));
  assert.throws(()=>rebind([peers[0]],sig(a),a.binding));
  assert.throws(()=>rebind([b,b],sig(a),a.binding));
  assert.throws(()=>rebind(peers,sig(a),null));
});
test('nested owners disambiguate siblings and never permit cross-menu rebinding',()=>{
  const a=control('Help','nav','Account');
  const b=control('Help','nav','Team');
  bind([a,b]);
  assert.notEqual(a.binding,b.binding);
  assert.throws(()=>rebind([b],sig(a),a.binding));
  const changed=control('Help','nav','Team');
  changed.scope.ambiguous=true;
  bind([changed]);
  assert.equal(changed.binding,null);
});
test('link destinations are part of identity, including when IDs are unchanged',()=>{
  const first={...control('Topics','nav'),role:'link',hrefKey:'old',stable:'same'};
  const next={...first,hrefKey:'new'};
  bind([first]);bind([next]);
  assert.throws(()=>rebind([next],sig(first),first.binding));
});
test('focus in another region cannot prove the requested destination',()=>{
  const link=(part,position)=>({...control('Teams',part),position,role:'link',front:true});
  const header=link('header',1),footer=link('footer',2);
  const first={boundary:{},modal:{count:0},paint:{stops:[header,footer]}};
  const last={...first,action:{sig:'key:Tab'},paint:{...first.paint,focused:header}};
  const rule={kind:'focus-bound',target:JSON.stringify({sequence:['Tab'],requested:{role:'link',name:'Teams',region:'footer'}})};
  assert.equal(decide(rule,[first,last]).defect,true);
  last.paint.focused=footer;
  assert.equal(decide(rule,[first,last]).defect,false);
  last.paint.stops=[footer,link('footer',3)];
  assert.equal(decide(rule,[first,last]).defect,null);
});
test('an unrelated banner must not pass as a dismissed cookie panel',()=>{
  const rule={kind:'collapsed',target:'@consent'};
  const f={notice:{count:1,consent:true}};
  const last={notice:{count:1,consent:false},action:{sig:'key:Escape'}};
  assert.equal(decide(rule,[f,last]).defect,null);
});

test('Chromium replays a renamed control after a wrapper and ID change, but never clicks the same label in another area', async t=>{
  const {createServer}=await import("node:http");
  const {openSession}=await import("../audit/discovery.mjs");
  const {hooks,replay}=await import("../audit/scoped.mjs");
  const before='<header><button id="old" type="button">New report</button></header>';
  const after='<header><div><button id="new" title="New report (R)" type="button" onclick="document.querySelector(\'dialog\').showModal()">New</button></div></header>';
  const duplicate='<main><button type="button">New report</button></main>';
  let header=before;
  const server=createServer((req,res)=>{
    res.writeHead(200,{'content-type':'text/html; charset=utf-8'});
    res.end('<!doctype html>'+duplicate+header+'<dialog><h2>Details</h2><button>Close</button></dialog>');
  });
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  t.after(()=>new Promise(resolve=>server.close(resolve)));
  const url='http://127.0.0.1:'+server.address().port+'/';
  const opts={width:900,height:700};
  const session=await openSession(url,opts,hooks);
  let original;
  try{
    const frame=await session.reset();
    await hooks.identify(session.page,frame);
    original=frame.controls.find(c=>c.scope.tree.some(([kind])=>kind==='header'));
    assert(original?.binding);
  } finally {await session.close()}
  const plan={...opts,route:[sig(original)],stable:[original.binding],
    rule:{kind:'expanded',target:JSON.stringify({kind:'dialog'})}};
  assert.equal((await replay(url,plan)).defect,true);
  header=after;
  assert.equal((await replay(url,plan)).defect,false);
  header='';
  await assert.rejects(replay(url,plan),/missing or ambiguous scoped control/);
});

test('a non-tabbable destination in a roving tablist must keep the original list and key sequence',async()=>{
  const {createHash}=await import('node:crypto');
  const {decide:judge}=await import('../audit/roving.mjs');
  const route=['Tab','ArrowRight'];
  const path=createHash('sha256').update(JSON.stringify(['tab','archive',[['tablist','views']],''])).digest('hex');
  const rule={kind:'focus-bound',target:JSON.stringify({path,name:'Archive',role:'tab',sequence:route})};
  const tab=(name,position)=>({name,position,front:true,onScreen:true,role:'tab',
    scope:{tree:[['main',''],['tablist','Views']],owner:''}});
  const start=tab('Recent',1),end=tab('Archive',2);
  const controls=[start,end];
  const frame=(name,focused)=>({boundary:{},modal:{count:0},action:name?{name}:null,
    controls,paint:{stops:[focused||start],focused}});
  const frames=[frame(null),frame('Tab',start),frame('ArrowRight',end)];
  assert.equal(judge(rule,frames).defect,false);
  assert.equal(judge(rule,[...frames.slice(0,2),frame('ArrowRight',start)]).defect,true);
  assert.equal(judge(rule,[...frames.slice(0,2),frame('ArrowLeft',end)]).defect,null);
  assert.equal(judge(rule,[...frames.slice(0,2),{...frames[2],controls:[...controls,end]}]).defect,null);
  end.scope.tree[1][1]='Other views';
  assert.equal(judge(rule,frames).defect,null);
});
