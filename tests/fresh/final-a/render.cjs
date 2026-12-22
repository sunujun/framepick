// node tests/fresh/final-a/render.cjs [output-directory]
const { chromium } = require("playwright"),
  path = require("node:path"),
  fs = require("node:fs");
const out = path.resolve(process.argv[2] || __dirname);
const pages = [],
  repeat = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join(""),
  row = (a, b) => `<section>${a}<span></span>${b}</section>`;
function add(lang, width, height, css, body) {
  pages.push({ lang, width, height, css, body });
}
const base = `
*{box-sizing:border-box}body{margin:0;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;color:#242522;letter-spacing:-.15px}
h1,h2,h3,p{margin:0}h1{font-size:34px;letter-spacing:-1px;line-height:1.22}button{color:inherit;font:inherit;background:none;border:1px solid #8886;border-radius:7px;padding:8px 16px;white-space:nowrap}
nav,section{display:flex;align-items:center;gap:24px}nav{padding:0 4vw;height:74px;border-bottom:1px solid #8884}span{flex:auto}small{opacity:.68;font-size:14px}main{margin:auto}hr{border:0;border-bottom:1px solid #8884;margin:22px 0}
.on{background:var(--accent,#212421);color:var(--on,#fff);border-color:transparent}
`;
add(
  "ko",
  1180,
  806,
  `
body{background:#f7f8fa;color:#192839;--accent:#264ab6}nav{background:white;color:#384b66}nav h2{color:#264ab6}nav b{color:#264ab6}
main{max-width:906px;padding-top:37px}h1{font-size:32px;letter-spacing:-1px}p{margin-top:6px;color:#586b7c;line-height:1.6}article{background:white;border:1px solid #dee4e9;border-radius:14px;padding:22px 29px;margin:20px auto}article h2{font-size:22px;margin-bottom:4px}button{font-size:15px;font-weight:500}div{line-height:1.7}i{font-style:normal;background:#e1f5eb;color:#118458;font-size:13px;border-radius:14px;padding:5px 9px}aside{background:#e2eafa;color:#34509d;padding:13px 20px;border-radius:10px}strong{display:grid;place-items:center;color:#1d4278;background:#eef4ff;width:44px;height:44px;border-radius:10px}hr{margin:19px 0}
`,
  `
<nav><h2>두잇 계정</h2>　 내 정보　 <b>보안 설정</b>　 연결한 앱　　 활동 기록<span></span><strong>윤</strong>윤솔 님　⌄</nav>
<main><h1>로그인 방법 관리</h1><p>내 계정에 접속할 때 사용할 인증 방법을 추가하거나 삭제할 수 있습니다.</p>
<article>${row(
    "<div><h2>패스키　<i>사용 중</i></h2><p>비밀번호 대신 기기의 지문이나 얼굴 인식으로 로그인합니다.</p></div>",
    "<button class=on>＋ 패스키 추가</button>",
  )}
<hr>
${row(
  '<strong><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="6" y="2" width="12" height="20" rx="2"/><path d="M10 19H14"/></svg></strong><div><b>내 휴대전화</b><br><small>등록일 2026. 8. 6.　　 마지막 사용 오늘 09:41</small></div>',
  "<button>이름 변경</button><button>삭제</button>",
)}
<hr>
${row(
  '<strong><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M1 20H23"/></svg></strong><div><b>집 노트북</b><br><small>등록일 2026. 7. 21.　 마지막 사용 어제 18:13</small></div>',
  "<button>이름 변경</button><button>삭제</button>",
)}
</article><article>
${row(
  "<div><h2>2단계 인증　<i>사용 중</i></h2><p>인증 앱과 복구 코드가 등록되어 있습니다.</p></div>",
  "<button>인증 수단 관리　›</button>",
)}
</article><aside>공용 컴퓨터에는 패스키를 등록하지 마세요.　 <u>패스키에 대해 알아보기</u></aside>
</main>`,
);
const seats = [
  "ooxxoo",
  "xxoxoo",
  "xooxxo",
  "xoxooo",
  "oooxox",
  "oooxxo",
  "xoxxox",
  "oooxoo",
  "xooxxo",
  "oxoxxx",
];
add(
  "en",
  1280,
  820,
  `
body{--accent:#006967;background:#f3f3ee;color:#102d2c}nav{background:#102d2c;color:white}nav h2{color:#beed98;letter-spacing:-1px}main{display:grid;grid-template-columns:460px 1fr;align-items:center;width:1110px;gap:88px;margin:28px auto}h1{font-size:41px;letter-spacing:-1.5px;margin:12px 0}article p{margin:7px 0 28px}aside{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;font-size:14px;margin:26px 0}figure{border:1px solid #cdd9d2;background:white;border-radius:14px;padding:26px;margin:24px 0}button{padding:12px 16px;font-weight:620}b{color:#006967}header{display:flex;align-items:center;gap:12px}i{display:block;width:27px;height:23px;border:1.5px solid #90b2b0;border-bottom-width:4px;background:#e6f4f2;border-radius:6px}
.x{background:#ececea;border-color:#dadbd8;color:#868881}.old{background:#fff2cc;border-color:#d99526;color:#855215}.new{background:#006967;border-color:#004543;color:white}
div{width:430px;background:white;margin:auto;border:2px solid #d8dad6;border-radius:82px 82px 15px 15px;padding:26px 18px}
div section{font-size:14px;display:grid;grid-template-columns:repeat(7,1fr);gap:8px;margin:9px 0;text-align:center;font-weight:600}
div i{font-style:normal;display:grid;place-items:center;width:100%;height:43px;font-size:14px}footer{text-align:center;font-size:14px;padding-top:5px;color:#728781}
`,
  `
<nav><h2>🌐　Field Air</h2>　 Manage trip　　 /　　 Booking X4J7WB<span></span>Help　　 Exit</nav>
<main><article><b>FA 681　　 •　　 May 14　　 •　　 Economy</b><h1>Change your seat</h1>
<p>Portland (PDX)　 →　 San Diego (SAN)</p>
<aside><header><i></i>Available</header><header><i class=x></i>Unavailable</header><header><i class=old></i>Current seat</header><header><i class=new></i>New selection</header></aside>
<figure>${row(
    "<h3>Sam Rivers</h3>",
    "<small>Passenger 1 of 1</small>",
  )}<hr>${row("Current seat", "<b>15D · Aisle</b>")}<br>${row(
    "New seat",
    "<b>14A · Window</b>",
  )}<hr>${row("Additional charge", "<b>$0.00</b>")}</figure>
${row(
  "<button>Cancel</button>",
  "<button class=on>Confirm seat change　 →</button>",
)}
</article>
<div><footer>↑　 Front of plane</footer><section>${Array.from(
    "ABC DEF",
    (l) => "<small>" + l + "</small>",
  ).join("")}</section>
${seats
  .map(
    (pattern, k) =>
      `<section>${repeat(7, (i) => {
        if (i === 3) return "<small>" + (k + 10) + "</small>";
        const idx = i > 3 ? i - 1 : i;
        const code = k + 10 + "ABCDEF"[idx];
        const state =
          code === "15D" ? "old" : code === "14A" ? "new" : pattern[idx];
        return `<i class="${state}">${
          state === "new" || state === "old" ? code : state === "x" ? "×" : ""
        }</i>`;
      })}</section>`,
  )
  .join("")}
<footer>Rows 10 – 19　 ·　 Show more ↓</footer></div></main>`,
);

const episodes = [
  [
    "새벽의 편지",
    "사라진 서점들에 대하여",
    "01:02:19",
    "오늘 오전 8:00",
    "#c09784",
  ],
  [
    "보는 라디오",
    "동네 극장은 누가 만들까",
    "42:20",
    "어제 오후 7:30",
    "#867eca",
  ],
  [
    "파도 연구소",
    "고래의 언어를 번역할 수 있을까",
    "28:14",
    "12월 7일",
    "#519ea0",
  ],
  [
    "산책 안내소",
    "빙판길 너머 첫눈을 만나는 숲",
    "51:08",
    "12월 5일",
    "#89834a",
  ],
  [
    "기억 수선실",
    "엄마가 물려준 초록색 스웨터",
    "33:11",
    "12월 3일",
    "#4e936f",
  ],
  [
    "비 오는 골목",
    "어떤 책상에 앉아 일하세요?",
    "47:32",
    "12월 1일",
    "#ca6c7a",
  ],
];
add(
  "ko",
  1330,
  848,
  `
body{background:#19181d;color:#f3f1f6;--accent:#e9d6fa;--on:#2d2142}main{display:grid;grid-template-columns:250px 1fr;height:750px}aside{padding:32px 23px;background:#121115;line-height:2.8}aside h2{color:#e0c0fc;margin-bottom:28px}aside h4{background:#373040;margin:9px 0;padding:0 12px;border-radius:7px}article{padding:32px 46px}article section{margin-bottom:22px}button{border-radius:30px;font-size:14px}table{width:100%;text-align:left;border-collapse:collapse}th,td{border-bottom:1px solid #39383d;padding:11px 8px}th,small{font-size:14px;color:#bcbac3;font-weight:400}div{width:52px;height:52px;border-radius:6px;display:grid;place-items:center;font:italic bold 27px Georgia}footer{height:98px;background:#242329;display:flex;align-items:center;gap:20px;padding:0 36px}b{font-size:17px}footer b{background:#e5c2ff;color:#30223f;padding:10px 16px;border-radius:44px}i{display:block;border-radius:5px;height:5px;flex:.7;background:linear-gradient(to right,#d6afe9 43%,#4d4b54 43%)}
`,
  `<main><aside><h2>◍　구름 소리</h2>　둘러보기<br>　검색<hr><small>보관함</small><h4>구독한 에피소드</h4>　나중에 듣기<br>　재생 기록<br>　저장한 파일<hr>　재생목록　 ＋</aside>
<article>${row("<h1>구독한 에피소드</h1>", "<button>▷　모두 재생</button>")}
${row(
  "<button class=on>안 들은 에피소드　6</button><button>모든 채널　⌄</button>",
  "<button>최신순　↓</button>",
)}
<table><tr><th></th><th>에피소드 / 채널</th><th>게시일</th><th>재생 시간</th><th>재생 대기열</th></tr>
${episodes
  .map(
    ([name, title, duration, date, color], i) =>
      `<tr><td><div style="background:${color}">${String.fromCharCode(
        65 + i,
      )}</div></td><td><b>${title}</b><br><small>${name}</small></td><td>${date}</td><td>${duration}</td><td><button>＋ 추가</button>　　 •••</td></tr>`,
  )
  .join("")}</table></article></main>
<footer><div style="background:#99719c">K</div><p>이번 주엔 어떤 음악을 들었나요<br><small>다락방 음악회</small></p><span></span>↶ 15　 <b>Ⅱ</b> 30 ↷　 <small>15:14</small><i></i><small>35:11</small><span></span>1.0 ×　　 음량　▰▰▰▰▱</footer>`,
);
const leaves = [
  [273, 410, -65, 0.91],
  [278, 380, 82, 0.87],
  [280, 288, -30, 1],
  [281, 297, 53, 0.84],
  [270, 206, 12, 0.68],
  [281, 340, -89, 0.72],
];
add(
  "en",
  1250,
  828,
  `
body{background:#f9f8f1;color:#273a28;--accent:#3f5d46}nav{border-color:#c1cbb9}nav h2{font:italic bold 29px Georgia}main{width:1100px;margin:38px auto}article{display:grid;grid-template-columns:520px 1fr;gap:58px;margin-top:32px}figure{background:#e6ebdc;margin:0;border-radius:4px;padding:20px;height:600px}footer{text-align:center;font:italic 17px Georgia}h1{font:55px/1.15 Georgia;letter-spacing:-2px;margin:14px 0 4px}h3{font:italic 23px Georgia;color:#60765b}h4{font-size:18px;margin:27px 0 5px}p{line-height:1.7;color:#394b37;font-size:17px}b{font-size:14px;text-transform:uppercase;letter-spacing:1.6px;color:#637055}section{gap:15px}button{border-radius:22px}hr{margin:25px 0}
`,
  `<nav><h2>Bracken Field Guide</h2>　 Species　　 Walks　　 About<span></span><button>⌕　Find a plant　　　　　　　　　　 </button>Saved (8)</nav>
<main>${row(
    "Plants　 /　 Trees　 /　 Fagaceae　 /　 American beech",
    "<button>‹　Previous</button><button>Next　›</button>",
  )}
<article><figure><svg viewBox="0 0 500 550"><path d="M230 500Q320 396 253 127" stroke="#74573b" stroke-width="6" fill="none"/>
${leaves
  .map(
    (
      [x, y, r, s],
      idx,
    ) => `<g transform="translate(${x} ${y})rotate(${r})scale(${s})"><path d="M0 0L0 -57" stroke="#6e5136" stroke-width="4"/><path d="M0 -32Q-111 -108 0 -244Q107 -98 0 -32" fill="${
      ["#729753", "#699352", "#477449", "#789b43", "#85a854", "#568144"][idx]
    }" stroke="#355334" stroke-width="1.4"/><path d="M0 -25V-239" stroke="#d2d89a" stroke-width="2"/>
${repeat(
  8,
  (j) =>
    `<path d="M0 ${-56 - 19 * j}l${[32, 42, 51, 51, 50, 41, 27, 16][j]} -26M0 ${
      -56 - 19 * j
    }l-${
      [32, 42, 51, 51, 50, 41, 27, 16][j]
    } -26" stroke="#c5d18f" fill="none" stroke-width="1.8"/>`,
)}
</g>`,
  )
  .join("")}</svg><footer>Plate 37　 ·　 Leaves and twig</footer></figure>
<div><b>Deciduous tree　 /　 Species 037</b><h1>American beech</h1><h3>Fagus grandifolia</h3><hr>
${row("Native range", "Eastern North America")}<br>${row(
    "Mature height",
    "18 – 24 m",
  )}
<hr><h4>How to identify it</h4>
<p>Look for smooth, pale gray bark and long, pointed buds. Each straight side vein ends at a small tooth on the leaf edge.</p>
<h4>Where it grows</h4>
<p>Check cool, shaded slopes with rich, well-drained soil. Young branches often retain their dry leaves through winter.</p><br>
<button class=on>＋　Save to field notes</button>　<button>Compare with birches</button>
</div></article></main>`,
);

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const labels = require("./cases.json");
  if (labels.length !== pages.length) throw Error("cases mismatch");
  const browser = await chromium.launch();
  try {
    for (const [idx, { lang, width, height, css, body }] of pages.entries()) {
      const { id } = labels[idx];
      const page = await browser.newPage({
        locale: lang,
        viewport: { width, height },
        offline: true,
      });
      await page.setContent(
        `<!doctype html><html lang="${lang}"><meta charset=utf-8><style>${base}${css}</style><body>${body}</body></html>`,
      );
      await page.evaluate(() => document.fonts.ready);
      const issues = await page.evaluate(() =>
        [
          document.documentElement,
          ...document.querySelectorAll(
            "article,main,aside,nav,section,td,div,button",
          ),
        ]
          .filter(
            (e) =>
              getComputedStyle(e).overflow !== "hidden" &&
              (e.scrollHeight > e.clientHeight + 1 ||
                e.scrollWidth > e.clientWidth + 1),
          )
          .map((e) => [
            e.tagName,
            e.scrollWidth - e.clientWidth,
            e.scrollHeight - e.clientHeight,
          ]),
      );
      if (issues.length) console.warn(id, issues);
      await page.screenshot({ path: path.join(out, id + ".png") });
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
