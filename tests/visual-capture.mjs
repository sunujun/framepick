import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:http";
import test from "node:test";
import { capture } from "../audit/visual-capture.mjs";

const viewport = { width: 390, height: 844 };

async function localServer(t, handler) {
  const server = createServer(handler).listen(0, "127.0.0.1");
  t.after(() => server.close());
  await once(server, "listening");
  return "http://127.0.0.1:" + server.address().port;
}

test("reject unsafe schemes, reserved services, invalid dimensions and secrets without echoing input", async () => {
  for (const url of [
    "https://example.org",
    "http://192.168.1.10:8000",
    "http://localhost:4699/",
    "http://127.0.0.1:5054/",
    "http://localhost:3100/?token=never-log-this",
  ]) {
    await assert.rejects(capture({ ...viewport, url }), /개발 서버/);
  }
  for (const size of [
    { width: 390.4 },
    { height: 319 },
    { width: 2561 },
    { height: 3001 },
  ]) {
    await assert.rejects(
      capture({ ...viewport, ...size, url: "http://localhost:3000" }),
      /크기|너비/,
    );
  }
  const run = spawn(process.execPath, ["audit/visual-capture.mjs"]);
  const out = [],
    err = [];
  run.stdout.on("data", (d) => out.push(d));
  run.stderr.on("data", (d) => err.push(d));
  run.stdin.end(
    JSON.stringify({
      ...viewport,
      url: "http://localhost:3401/?auth=never-log-this",
    }),
  );
  await once(run, "close");
  assert.match(JSON.parse(Buffer.concat(out)).error, /개발 서버/);
  assert.doesNotMatch(
    Buffer.concat([...out, ...err]).toString(),
    /never-log-this/,
  );
});

test("block mutations and cross-origin requests, wait for late content, measure styles, ignore scrollports", async (t) => {
  const log = [];
  const foreign = await localServer(t, (req, res) => {
    log.push("other-origin");
    res.end();
  });
  const url = await localServer(t, (req, res) => {
    log.push(req.method);
    if (req.url === "/data") return setTimeout(() => res.end("검색 결과"), 800);
    res.writeHead(200, { "content-type": "text/html;charset=utf-8" });
    res.end(`<!doctype html><style>
      * {margin:0} button {font-size:19px; border-radius:9px;}
      #panel {width:320px;overflow-x:auto;} #panel button{width:620px;}
    </style>
    <main>
      <button id="result">준비 중</button>
      <div id="panel"><button>내부 스크롤</button></div>
      <input type="password" value="never-log-this">
      <a href="/profile?token=never-log-this">프로필</a>
      <script>
      fetch('/save',{method:'POST'}).catch(()=>{});
      fetch('${foreign}/image').catch(()=>{});
      fetch('/data').then(r=>r.text()).then(value=>document.getElementById('result').textContent=value);
      </script>
    </main>`);
  });
  const { png, ...info } = await capture({ ...viewport, url });
  const image = Buffer.from(png, "base64");
  assert.equal(image.readUInt32BE(16), viewport.width);
  assert.equal(image.readUInt32BE(20), viewport.height);
  assert.equal(info.overflowX, 0);
  assert.deepEqual(info.overflow, []);
  assert.deepEqual(info.unstable, []);
  assert.ok(info.blocked >= 2);
  assert.ok(log.length >= 2 && log.every((m) => m === "GET"));
  assert.doesNotMatch(JSON.stringify(info), /never-log-this/);
  const sample = info.elements.find((el) => el.label === "검색 결과");
  assert.equal(sample.fontSize, "19px");
  assert.equal(sample.radius, "9px");
});

test("detect true overflow and isolate animated content from two viewport captures", async (t) => {
  const url = await localServer(t, (req, res) => {
    res.writeHead(200, { "content-type": "text/html;charset=utf-8" });
    res.end(`<!doctype html><style>
      *{margin:0} button{position:absolute;left:340px;width:100px;top:60px;height:44px}
      #changing{position:absolute;left:30px;top:120px;width:40px;height:52px}
    </style>
    <main><button>정렬 기준</button><div id="changing"></div></main>
    <script>
      let v=10;
      setInterval(()=>{v=(v+34)%255;document.getElementById('changing').style.background='rgb('+v+',0,0)'},95);
    </script>`);
  });
  const result = await capture({ ...viewport, url });
  assert.equal(result.overflowX, 50);
  assert.ok(
    result.overflow.some((v) => v.label === "정렬 기준" && v.excess === 50),
  );
  const region = result.unstable[0];
  assert.ok(
    region.x <= 30 &&
      region.y <= 120 &&
      region.x + region.w >= 70 &&
      region.y + region.h >= 172,
  );
  assert.ok(region.w < 72 && region.h < 80);
});
