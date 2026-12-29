import {test} from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {openSession, replay, decision} from "../audit/discovery.mjs";
const width=390,height=844;
const sig=(name)=>JSON.stringify(["button",name,1]);
const rule={kind:"collapsed",target:""};
const plan={width,height,rule,route:[sig("Menu"),sig("Preferences"),"key:Escape"]};

test("an actual nested path can be rediscovered by role on a shifted page",async t=>{
  const server=http.createServer((req,res)=>{
    res.setHeader("Content-Type","text/html");
    if(req.url==="/changed")return res.end('<button>Options</button>');
    res.end(`${req.url==="/ok"?'<button>Extras</button>':''}
      <button onclick="panel.hidden=false">Menu</button>
      <div role="menu" id="panel" hidden><button onclick="dlg.showModal()">Preferences</button></div>
      <dialog id="dlg" ${req.url==="/bug"?'oncancel="event.preventDefault()"':''}><button>Close</button></dialog>`);
  });
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  t.after(()=>server.close());
  const url='http://127.0.0.1:'+server.address().port;
  assert.equal((await replay(url+'/bug',plan)).defect,true);
  assert.equal((await replay(url+'/ok',plan)).defect,false);
  await assert.rejects(replay(url+'/changed',plan),/route/);
  await assert.rejects(replay(url+'/bug',{...plan,route:["key:Enter"]}));
  await assert.rejects(openSession("https://example.com",plan));
});
test("unopened surfaces and ambiguous missing evidence never pass",()=>{
  const s={dialogs:0,expanded:0,popovers:0,layers:0,controls:[],visible:[],focus:""};
  assert.equal(decision(rule,[s,s]).defect,null);
  assert.equal(decision({kind:'focus-return'},[s,s]).defect,null);
});

test('replay disambiguates a relabelled trigger using the original stable ID',async t=>{
 const server=http.createServer((req,res)=>{
   res.setHeader('Content-Type','text/html');
   res.end('<button id="preferences" onclick="d.showModal()">'+(req.url==='/old'?'Show':'Options')+'</button><dialog id="d">Settings</dialog>');
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));t.after(()=>server.close());
 const url='http://127.0.0.1:'+server.address().port;
 const env=await openSession(url+'/old',plan);
 let stable;
 try{stable=(await env.reset()).controls[0].stable}finally{await env.close()}
 assert.match(stable,/^[a-f0-9]{64}$/);
 assert.equal((await replay(url+'/new',{width,height,rule,route:[sig('Show'),'key:Escape'],stable:[stable,null]})).defect,false);
});

test("focus wrap uses a pre-action boundary and a real focus change",()=>{
 const field={boundary:{index:0,last:3,token:1,lastToken:9}};
 const last={boundary:{index:3,last:3,token:9,lastToken:9}};
 assert.equal(decision({kind:"wrap"},[field,last]).defect,false);
 assert.equal(decision({kind:"wrap"},[field,{boundary:{index:-1,token:0}}]).defect,true);
 assert.equal(decision({kind:"wrap"},[last,last]).defect,null);
});
