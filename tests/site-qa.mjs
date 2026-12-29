import assert from "node:assert/strict";
import test from "node:test";
import { once } from "node:events";
import http from "node:http";
import { mkdtemp, rm, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright";

test("QA never uses a private or infrastructure host as a custom page", async () => {
  const { target } = await import("../audit/qa.mjs");
  for (const url of ["https://invalid.example","http://localhost:4699","http://127.0.0.1:4807",
    "http://127.0.0.1:3000/?token=abc","http://127.0.0.1:3000@other.example/"])
    await assert.rejects(target(url));
  assert.equal(await target("http://127.0.0.1:3000/demo"),"http://127.0.0.1:3000/demo");
});

test("QA compares both frames, checks focused element clipping and blocks writes", async t => {
  const { capture, custom } = await import("../audit/qa.mjs");
  const dir = await mkdtemp(join(tmpdir(),"qa-test-"));
  const log=[];
  const server=http.createServer((req,res)=>{
    log.push(req.method);
    res.writeHead(200,{"Content-Type":"text/html"});
    res.end(`<input id="edit" oninput="this.style.transform='translateY(900px)';fetch('/save',{method:'POST'}).catch(()=>{})">`);
  }).listen(0,"127.0.0.1");
  t.after(async()=>{server.close();await rm(dir,{recursive:true,force:true});});
  await once(server,"listening");
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const spec=custom({url:"http://127.0.0.1:"+server.address().port,goal:"Type in the field",viewport:"desktop",
    steps:[{action:"fill",selector:"#edit",value:"private string"}],
    checks:["visible","focused","stable","inViewport","value"].map(kind=>({kind,selector:"#edit",value:kind==="value"?"private string":""}))});
  const item=await capture(browser,spec,"001",dir);
  assert.equal(item.truth,null);
  assert.deepEqual(item.checks.filter(c=>c.source==="scenario").map(c=>c.passed),[true,true,false,false,true]);
  assert.ok(item.checks.some(c=>c.source==="common"&&!c.passed));
  assert.ok(!JSON.stringify(item).includes("private string"));
  assert.ok(!log.includes("POST"));
  assert.notDeepEqual(await readFile(join(dir,"001-before.jpg")),await readFile(join(dir,"001-after.jpg")));
});

test("local-only QA proxy rejects cross-origin traffic before resolution",async t=>{
  const { createGuard } = await import("../audit/guard.mjs");
  const guard=await createGuard("http://127.0.0.1:3001",{allowLocal:true,localOnly:true});
  t.after(()=>guard.close());
  const status=await new Promise((resolve,reject)=>{
    http.get(guard.proxy,{path:"http://127.0.0.1:3002/path"},res=>{
      res.resume();
      resolve(res.statusCode);
    }).on("error",reject);
  });
  assert.equal(status,403);
  await assert.rejects(createGuard("https://localhost:3001",{allowLocal:true,localOnly:true}).then(async g=>{await g.close()}));
});
