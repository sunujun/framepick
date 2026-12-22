import assert from "node:assert/strict";
import dns from "node:dns/promises";
import { once } from "node:events";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import http from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { audit } from "../audit/run.mjs";

async function fixture(t, html, status = 200) {
  // Chromium can attempt background connections even for a standalone page.
  // The guard rejects non-fixture DNS answers before opening any connection.
  t.mock.method(dns, "lookup", async () => [
    { address: "127.0.0.1", family: 4 },
  ]);
  const dir = await mkdtemp(join(tmpdir(), "framepick-browser-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const hits = [];
  const server = http.createServer((req, res) => {
    hits.push(req.method + " " + req.url);
    if (req.url === "/missing") return res.writeHead(404).end();
    if (!req.url.startsWith("/screen")) return res.writeHead(204).end();
    res.writeHead(status, { "Content-Type": "text/html; charset=utf-8" });
    res.end(`<!doctype html><html ${html} </html>`);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const { port } = server.address();
  // Keep this browser run independent of development and reference-capture jobs.
  const env = {
    FRAMEPICK_PORT: process.env.FRAMEPICK_PORT,
    FRAMEPICK_AUDIT_REFERENCE: process.env.FRAMEPICK_AUDIT_REFERENCE,
  };
  process.env.FRAMEPICK_PORT = "4699";
  process.env.FRAMEPICK_AUDIT_REFERENCE = "0";
  t.after(() => {
    for (const [key, value] of Object.entries(env)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  });
  const base = `http://127.0.0.1:${port}/screen`;
  async function run(options = {}) {
    return audit({ url: base, allowLocal: true, ...options, full: false }, dir);
  }
  async function screenshot(width, height) {
    assert.deepEqual(await readdir(dir), ["screen.png"]);
    const png = await readFile(join(dir, "screen.png"));
    assert.equal(png.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
    assert.equal(png.readUInt32BE(16), width);
    assert.equal(png.readUInt32BE(20), height);
    return png;
  }
  return { base, hits, run, screenshot };
}

const head = `<head><title>검사 예시</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="data:,">
  <style>
    body { margin: 0 }
    button { width: 80px; height: 36px }
    :focus { outline: 3px solid blue; box-shadow: none }
    .plain:focus { outline: none; box-shadow: none }
  </style></head>`;
const pixel =
  'data:image/svg+xml,%3Csvg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/%3E';

test("local auditing requires explicit opt-in and excludes Framepick itself", async (t) => {
  const { run, base, hits } = await fixture(t, ">denied");
  await assert.rejects(run({ allowLocal: false }), /주소/);
  process.env.FRAMEPICK_PORT = new URL(base).port;
  await assert.rejects(run(), /주소/);
  assert.deepEqual(hits, []);
});

test("real desktop capture, visible text, named controls and keyboard focus without submitting or retaining secrets", async (t) => {
  const { run, base, hits, screenshot } = await fixture(
    t,
    `lang="ko">${head}
    <main><h1>회원 관리</h1><h2>연락처</h2>
    <img alt="" src='${pixel}'><img alt="도움말" src='${pixel}'>
    <form method="post" action="/submit">
      <button type="button" aria-label="검색"></button>
      <button type="button" class="plain">닫기</button>
      <label>메일<input type="email" name="mail"></label>
      <label>비밀번호<input type="password" value="private-password"></label>
      <input type="hidden" value="private-hidden">
      <a href="#help">도움말</a><button>저장</button>
    </form></main>
    <script>document.querySelector('input[type=email]').value =
      location.search ? 'private-first@example.invalid' : 'private-second@example.invalid';</script>`,
  );
  const result = await run({
    url: base + "?visit=first#section",
    expectText: "회원 관리",
  });
  assert.equal(result.finalUrl, base);
  assert.equal(result.status, 200);
  assert.equal(result.lighthouse, null);
  assert.equal(result.timings.lighthouse, 0);
  assert.deepEqual(result.assertion, { text: "회원 관리", passed: true });
  assert.deepEqual(result.dom, {
    lang: "ko",
    headings: 2,
    h1: 1,
    images: 2,
    missingAlt: 0,
    inputs: 2,
    buttons: 3,
    links: 1,
    overflow: 0,
  });
  assert.deepEqual(result.evidence.heading, ["회원 관리", "연락처"]);
  assert.deepEqual(result.evidence.actions, ["검색", "닫기", "저장"]);
  assert.deepEqual(
    result.issues.filter((i) => i.source === "DOM"),
    [],
  );
  assert.equal(result.keyboard.checked, 6);
  assert.equal(result.keyboard.unmarked, 1);
  assert.deepEqual(result.keyboard.steps.slice(0, 2), [
    { role: "button", name: "검색", visible: true },
    { role: "button", name: "닫기", visible: false },
  ]);
  assert.ok(
    result.issues.some(
      (i) => i.source === "Playwright" && i.title.includes("초점"),
    ),
  );
  assert.deepEqual(result.console, { errors: 0, failed: 0, blocked: 0 });
  assert.doesNotMatch(JSON.stringify(result), /private-|visit=|#section/);
  const first = await screenshot(1280, 800);
  const second = await run();
  assert.equal(second.assertion, null);
  assert.doesNotMatch(JSON.stringify(second), /private-/);
  // Different visible email values must be masked, yielding the same PNG.
  assert.ok(
    first.equals(await screenshot(1280, 800)),
    "unmasked value changed screenshot",
  );
  assert.ok(
    hits.every((hit) => hit.startsWith("GET ") && !hit.includes("/submit")),
  );
});

test("mobile failure evidence separates missing alt, hidden text, overflow, HTTP, console and blocked requests", async (t) => {
  const { run, hits, screenshot } = await fixture(
    t,
    `>${head}
    <main><h2>다시 시도</h2><p hidden>접수 완료</p>
      <img alt="" src='${pixel}'><img src='${pixel}'>
      <button aria-label="새로고침"></button><button></button>
      <div style="width:480px">상세 내용</div>
    </main>
    <script>
      console.error("private-console");
      fetch("/missing");
      fetch("/write", {method: "POST"}).catch(() => {});
    </script>`,
    503,
  );
  const result = await run({ device: "mobile", expectText: "접수 완료" });
  await screenshot(390, 844);
  assert.equal(result.status, 503);
  assert.match(result.warning, /503/);
  assert.match(result.warning, /전송/);
  assert.equal(result.dom.lang, "");
  assert.equal(result.dom.h1, 0);
  assert.equal(result.dom.headings, 1);
  assert.equal(result.dom.images, 2);
  assert.equal(result.dom.missingAlt, 1);
  // Chromium rounds the document extent when it scales a wide mobile page.
  assert.ok(Math.abs(result.dom.overflow - 90) <= 1);
  const find = (pattern) =>
    result.issues.find((i) => i.source === "DOM" && pattern.test(i.title));
  assert.ok(find(/언어/));
  assert.ok(find(/제목/));
  assert.equal(find(/alt/).count, 1);
  assert.match(find(/alt/).selector, /img:nth-of-type\(2\)$/);
  assert.equal(find(/버튼/).count, 1);
  assert.match(find(/버튼/).selector, /button:nth-of-type\(2\)$/);
  assert.ok(find(/가로/));
  assert.deepEqual(result.assertion, { text: "접수 완료", passed: false });
  assert.ok(
    result.issues.some((i) => i.source === "Playwright" && i.level === "error"),
  );
  assert.deepEqual(result.console, { errors: 1, failed: 1, blocked: 1 });
  assert.deepEqual(Object.fromEntries(result.failures), {
    "console.error": 1,
    "HTTP 404 · fetch": 1,
  });
  assert.doesNotMatch(JSON.stringify(result), /private-console/);
  assert.ok(hits.includes("GET /missing"));
  assert.ok(
    hits.every((hit) => hit.startsWith("GET ") && !hit.includes("/write")),
  );
});

test("populated fields and options stay out of labels, keyboard names and captures", async (t) => {
  const { run, base, screenshot } = await fixture(
    t,
    `lang="ko">${head}
    <main><h1>신청 정보</h1>
      <label id="choice">지역<select style="width:200px"><option>private-option</option></select></label>
      <button aria-labelledby="choice"></button>
      <label>이름<input type="text"></label>
      <label>메모<textarea></textarea></label>
      <div contenteditable="true" style="width:200px;height:48px" aria-label="설명"></div>
      <iframe title="외부 양식" srcdoc="<input>"></iframe>
    </main>
    <script>
      const value = location.search ? 'private-first' : 'private-second';
      document.querySelector('option').textContent = value;
      document.querySelector('input').value = value;
      document.querySelector('textarea').value = value;
      document.querySelector('[contenteditable]').textContent = value;
      window.addEventListener('load', () => {
        document.querySelector('iframe').contentDocument.querySelector('input').value = value;
      });
    </script>`,
  );
  const first = await run();
  assert.doesNotMatch(JSON.stringify(first), /private-/);
  assert.deepEqual(first.evidence.fields, ["지역", "이름", "메모"]);
  assert.deepEqual(first.evidence.actions, ["지역", "지역"]);
  assert.equal(first.keyboard.steps[0].name, "지역");
  const before = await screenshot(1280, 800);
  const second = await run({ url: base + "?change=1" });
  assert.doesNotMatch(JSON.stringify(second), /private-/);
  assert.ok(
    before.equals(await screenshot(1280, 800)),
    "values leaked into screenshot",
  );
});

test("delayed content replaces the loading shell before capture and text checks", async (t) => {
  const { run } = await fixture(
    t,
    'lang="ko">' +
      head +
      '<nav>Home</nav><main>Loading…</main><script>setTimeout(()=>document.querySelector("main").innerHTML="<h1>작업 내역</h1>",1150)</script>',
  );
  const plain = await run();
  assert.equal(plain.dom.h1, 1);
  assert.equal(plain.warning, "");
  const checked = await run({ expectText: "작업 내역" });
  assert.equal(checked.assertion.passed, true);
  assert.equal(checked.dom.h1, 1);
});

test("a full-screen child document is flagged, not confused with an empty website", async (t) => {
  const { run } = await fixture(
    t,
    'lang="ko">' +
      head +
      "<iframe style='width:100%;height:760px' srcdoc='<h1>임베드</h1>'></iframe>",
  );
  const report = await run();
  assert.equal(report.dom.h1, 0);
  assert.ok(
    report.issues.some(
      (i) => i.source === "DOM" && i.title.includes("별도 프레임"),
    ),
  );
});

test("content behind an opaque loading layer is checked after it clears", async (t) => {
  const { run } = await fixture(
    t,
    'lang="ko">' +
      head +
      '<main><h1>기록</h1></main><div style="position:fixed;inset:0;background:white">Loading...</div><script>setTimeout(()=>{document.querySelector("div").remove();document.querySelector("main").innerHTML+="<h2>저장됨</h2>"},1150)</script>',
  );
  const report = await run();
  assert.equal(report.dom.headings, 2);
  assert.equal(report.warning, "");
});

test("task observations count visible peers only and skip navigation, obscured controls and content outside the viewport", async (t) => {
  const { run } = await fixture(
    t,
    'lang="ko">' +
      head +
      '<nav><a href="/">navigation-only</a></nav><article style="display:none">hidden-article</article>' +
      '<main><h1>과정</h1><ul><li><a href="#1">first</a></li><li><a href="#2">second</a></li><li><a href="#3">third</a></li></ul>' +
      '<div style="position:relative;width:150px;height:45px"><button>covered</button><div style="position:absolute;inset:0;background:white"></div></div>' +
      '<div style="height:1000px"></div><button>below-fold</button></main>',
  );
  const { evidence } = await run();
  const facts = evidence.layout.join(" ");
  assert.match(facts, /3 peer lis: first \| second \| third/);
  assert.match(facts, /h1 과정/);
  assert.doesNotMatch(
    facts,
    /below-fold|navigation-only|covered|hidden-article/,
  );
});
