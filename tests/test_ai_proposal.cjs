// node --test tests/test_ai_proposal.cjs. Synthetic inputs, no Framepick server.
const test = require("node:test");
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const modulePromise = import("../web/ai-proposal.js");
const section = (kind, title, ...items) => ({ kind, title, items });
const job = (sections, extra = {}) => ({
  result: {
    category: "대시보드",
    purpose: "분석 원문",
    layout: "본문과 목록의 간격을 늘립니다.",
    findings: [
      { area: "목록", fix: "텍스트 대비를 높이고 버튼 사이 간격을 넓히세요." },
    ],
    design: {
      title: "이번 주 이용 현황",
      cta: "새 기록 추가",
      sections,
      ...extra,
    },
  },
});
const image = {
  colors: ["#141B27", "#A3ADBE", "#2E394B", "#E4E8F0", "#A4C2EE"],
  theme: "다크",
  notes: "비공개 메모",
  title: "공개하지 않을 파일명",
  report: { text: "OCR 원문", regions: [{ text: "민감한 정보" }] },
};
const dashboard = [
  section("tabs", "조회 기간", "이번 주", "지난주", "이번 달"),
  section(
    "metrics",
    "사용 지표",
    "실행 시간 1,234.56ms",
    "이번 달 비용 | $12,930.50",
    "성공률 93.2%",
    "처리 완료 34건",
  ),
  section("list", "최근 기록", "주문번호 검색", "주문 상세", "실시간 확인"),
  section("actions", "다른 작업", "새 기록 추가", "기록 내보내기", "기간 설정"),
  section("notice", "안내", "오늘 오전에 수집된 결과입니다."),
];
test("only model design and validated colors are exported", async () => {
  const { makeAIProposal } = await modulePromise;
  const html = makeAIProposal(image, job(dashboard));
  assert.match(html, /이번 주 이용 현황/);
  assert.match(html, /처리 완료/);
  assert.match(html, /\$12,930\.50/);
  assert.doesNotMatch(
    html,
    /민감한 정보|OCR 원문|비공개 메모|파일명|분석 원문|버튼 사이/,
  );
  assert.match(html, /default-src 'none'/);
  assert.match(html, /form-action 'none'/);
  assert.match(html, /base-uri 'none'/);
  assert.equal(html, makeAIProposal(image, job(dashboard)));
  assert.doesNotThrow(() =>
    makeAIProposal(null, { result: { design: { sections: [null, {}, 1] } } }),
  );
  assert.doesNotThrow(() => makeAIProposal());
});
test("renders the suggested structure, wraps Korean text and never requests resources", async () => {
  const { makeAIProposal } = await modulePromise;
  const bad =
    '</title></style><img src="https://invalid.example"><script>boom()</script>';
  const hostile = job(
    [
      section("list", bad, bad, "긴문구".repeat(60)),
      section("tabs", "필터", "내필터".repeat(40)),
      section("form", "정보 입력", "테스트 양식".repeat(16)),
      section("unknown", bad, "누락"),
    ],
    { title: bad, cta: bad },
  );
  const form = job(
    [
      section("form", "인증 정보", "이메일", "비밀번호"),
      section("actions", "다른 방법", "로그인", "가입하기"),
    ],
    { title: "로그인", cta: "로그인" },
  );
  form.result.category = "로그인";
  const browser = await chromium.launch({
    executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
  });
  try {
    const p = await browser.newPage();
    const requests = [],
      errors = [];
    p.on("request", (r) => requests.push(r.url()));
    p.on("pageerror", (e) => errors.push(e.message));
    for (const width of [240, 320, 390, 720, 1200]) {
      await p.setViewportSize({ width, height: 740 });
      for (const [v, j] of [
        [image, job(dashboard)],
        [{ theme: "라이트", colors: ["#ffffff", "#ffcc00"] }, form],
        [{ colors: [bad, "#fff;url(foo)", null] }, hostile],
      ]) {
        await p.setContent(makeAIProposal(v, j));
        assert.equal(
          await p.locator("script,img,iframe,object,embed,a,link,form").count(),
          0,
        );
        assert.doesNotMatch(
          await p.locator("style").textContent(),
          /url\(|NaN|Infinity/,
        );
        assert.equal(
          await p.locator("h1").textContent(),
          j.result.design.title,
        );
        if (j === form) {
          assert.equal(
            await p.locator("button").filter({ hasText: "로그인" }).count(),
            1,
          );
          assert.equal(await p.locator("input:disabled").count(), 2);
        } else if (j !== hostile) {
          assert.deepEqual(
            await p
              .locator("section")
              .evaluateAll((es) => es.map((el) => el.className)),
            dashboard.map((s) => s.kind),
          );
          assert.equal(
            await p
              .locator("button")
              .filter({ hasText: "새 기록 추가" })
              .count(),
            1,
          );
          assert.ok(
            (await p.locator(".metrics").textContent()).includes("1,234.56ms"),
          );
        }
        const overflow = await p.evaluate(() =>
          [
            document.documentElement,
            ...document.querySelectorAll(
              "h1,h2,p,section,button,li,dt,dd,label",
            ),
          ]
            .filter((el) => el.scrollWidth > el.clientWidth + 1)
            .map((el) => el.tagName + "." + el.className),
        );
        assert.deepEqual(
          overflow,
          [],
          "overflow at " + width + "px: " + overflow.join(","),
        );
      }
    }
    assert.deepEqual(requests, []);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("status emphasis uses only explicit outcomes and bounded percentages", async () => {
  const { makeAIProposal } = await modulePromise;
  const html = makeAIProposal(
    image,
    job([
      section(
        "metrics",
        "검사 결과",
        "실패: 0개",
        "통과: 2개",
        "성공률 100.5%",
        "이전 성공률 42%",
      ),
      section(
        "list",
        "최근 검사",
        "로그인 (실패)",
        "결제 처리 (통과)",
        "재시도",
        "파일 경로: basket.py",
      ),
      section("notice", "실패 원인", "잘못된 수량"),
    ]),
  );
  const markup = html.slice(html.indexOf("<body>"));
  assert.doesNotMatch(markup, /class="warn"><dt>실패/);
  assert.match(markup, /class="good"><dt>통과/);
  assert.match(markup, /<small class="warn">실패<\/small>/);
  assert.match(markup, /<small class="good">통과<\/small>/);
  assert.match(markup, /<span>파일 경로<\/span><strong>basket.py/);
  assert.ok(markup.includes("--fraction:42%"));
  assert.ok(!markup.includes("--fraction:100.5%"));
});

test("contrast survives bright, muted and near-black source swatches", async () => {
  const { makeAIProposal } = await modulePromise;
  function luminance(hex) {
    return hex
      .slice(1)
      .match(/../g)
      .map((c) => parseInt(c, 16) / 255)
      .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
      .reduce((sum, x, i) => sum + x * [0.2126, 0.7152, 0.0722][i], 0);
  }
  for (const theme of ["다크", "라이트"])
    for (const color of [
      "#fafafa",
      "#000000",
      "#ffffff",
      "#1111ff",
      "#ffcc00",
      "#00ff99",
      "#808080",
    ]) {
      const html = makeAIProposal({ theme, colors: [color] });
      const shades = Object.fromEntries(
        [...html.matchAll(/--([a-z]+):(#[0-9a-f]{6})/gi)].map(([, k, v]) => [
          k,
          luminance(v),
        ]),
      );
      for (const [text, bg] of [
        ["sub", "page"],
        ["accent", "page"],
        ["sub", "panel"],
        ["warn", "warning"],
        ["sub", "warning"],
        ["accent", "inverse"],
        ["ink", "page"],
        ["ink", "wash"],
        ["good", "panel"],
      ]) {
        const ratio =
          (Math.max(shades[text], shades[bg]) + 0.05) /
          (Math.min(shades[text], shades[bg]) + 0.05);
        assert.ok(ratio >= 4.5, [theme, color, text, bg, ratio].join(" "));
      }
    }
});
