// node tests/fresh/reserve-b/render.cjs [output-directory]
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
  1200,
  748,
  `
body{background:#17171b;color:#fcfcff;--accent:#d74953}nav h2{color:#ef6a70}main{width:1060px;text-align:center;margin-top:48px}h1{font:500 71px Menlo;letter-spacing:-5px;margin:14px 0 42px}figure{border-radius:12px;border:1px solid #38383e;background:#202025;margin:22px 0 37px;padding:14px}small{font:14px Menlo}article{color:#ff7980}button{padding:12px 28px;font-size:18px;border-radius:30px}svg{width:100%;display:block}section{margin-bottom:10px}
`,
  `<nav><h2>◉　소리채집</h2>　 녹음 목록 <span></span>내장 마이크　⌄　　 WAV　·　48 kHz</nav>
<main><article>●　녹음 중</article><h1>00:01:24.3</h1>
<figure>${row("<small>01:20</small>", "<small>01:24</small>")}
<svg viewBox="0 0 1000 160"><path d="M0 80H1000" stroke="#555"/><g stroke="#fa676f" stroke-width="3" stroke-linecap="round">${repeat(
    244,
    (i) => {
      let h =
        2 +
        Math.abs(Math.sin(i * 0.08) * Math.cos(i * 0.9) * Math.cos(i * 0.03)) *
          72;
      return `<path d="M${4 * i + 3} ${80 - h}v${2 * h}"/>`;
    },
  )}</g><path d="M984 0V160" stroke="white"/></svg>
${row(
  "<small>MONO　 ▰▰▰▰▰▰▰▰▰▰▰▰▱▱▱</small>",
  "<small>−16 dB</small>",
)}</figure><button>Ⅱ　일시 정지</button>　<button class=on>■　녹음 중지</button><br><br><small>Space　 일시 정지 / 녹음 계속</small></main>`,
);
add(
  "en",
  1380,
  805,
  `
body{background:#f3f6fa;color:#102142}nav{background:#152645;color:white}nav b{color:#abf4d5}main{width:1230px;margin:30px auto}section{margin-bottom:22px}article,figure{flex:1;background:white;border:1px solid #dde3ef;padding:23px;margin:0;border-radius:10px}figure h1{margin:12px 0}article{height:385px}article section{margin-bottom:5px}div{background:#edf0fc;border-radius:5px;margin-bottom:20px}div:before{content:"";background:#435bbe;border-radius:6px;display:block;height:12px;width:var(--w)}figure b{color:#14754d}svg{width:100%;margin-top:24px}
`,
  `<nav><h2>▧ Signalcall</h2>Overview　 Teams　 Agents <span></span><b>●　Live</b> Last sync 14:22:09</nav>
<main>${row(
    "<h1>Contact center</h1>",
    "<button>All queues　⌄</button><button>Today　⌄</button>",
  )}
<section>${["Calls received", "Avg. wait", "Answered", "Available agents"]
    .map(
      (t, i) =>
        `<figure>${t}<h1>${["6,218", "34 sec", "94.5%", "128"][i]}</h1><b>${
          ["↑ 8.2%", "↓ 11 sec", "↑ 1.4 pp", "↑ 7"][i]
        }</b>　<small>vs yesterday</small></figure>`,
    )
    .join("")}</section>
<section><article style="flex:1.7"><h3>Call volume by hour</h3><svg viewBox="0 0 700 270">
${repeat(
  5,
  (i) =>
    `<path d="M42 ${15 + i * 53}H690" stroke="#d4dce8"/><text x="3" y="${
      20 + i * 53
    }">${900 - i * 200}</text>`,
)}
${[59, 73, 96, 78, 91, 86, 63, 83, 68, 49, 56]
  .map(
    (v, i) =>
      `<rect x="${58 + i * 57}" y="${227 - 2 * v}" width="36" height="${
        2 * v
      }" rx="6" fill="#566dd2"/><text x="${51 + i * 57}" y="257">${
        4 + i
      }:00</text>`,
  )
  .join("")}</svg></article>
<article><h3>Waiting now</h3><br>${[
    "Billing",
    "Returns",
    "Orders",
    "Support",
    "Other",
  ]
    .map(
      (t, i) =>
        row(t, "<b>" + [23, 18, 13, 8, 4][i] + "</b>") +
        '<div style="--w:' +
        [92, 72, 52, 32, 16][i] +
        '%"></div>',
    )
    .join("")}</article></section></main>`,
);
add(
  "ko",
  1120,
  730,
  `body{background:#f4f5ff;color:#34235b;--accent:#6342ce}nav{border:0}main{width:520px;margin-top:14px;background:white;padding:42px;box-shadow:0 20px 50px #3214520e;border-radius:22px}h1{margin:15px 0}p{margin:17px 0 22px;color:#645c71}section{margin:9px 0;border:1px solid #dad4e7;padding:17px;border-radius:10px}section:first-of-type{color:#6941c5;background:#f6f1ff;border-color:#6941c5}button{width:100%;margin:18px 0;padding:13px}footer{text-align:center}`,
  `
<nav><h2>Orbit　 <small>비즈니스 계정</small></h2><span></span>한국어　⌄</nav><main><small>지구 연구소　/　hana@example.org</small><h1>로그인하려면<br>본인 확인이 필요해요</h1>
<p>등록된 방법 중 하나를 선택해 주세요.</p>${row(
    "◉　 휴대전화로 승인 요청 받기",
    "••93",
  )}${row("○　 인증 앱의 6자리 코드 사용", "")}${row(
    "○　 보안 키로 인증하기",
    "",
  )}<button class=on>계속해서 로그인</button><footer>다른 계정으로 로그인</footer></main>`,
);

add(
  "ko",
  1330,
  752,
  `
body{background:#111e22;color:#eaf4f4}nav{height:63px}nav h2,b{color:#60decf}main{max-width:1190px;margin:28px auto}article{display:grid;grid-template-columns:2fr 1fr;gap:22px}figure{background:#1b2f33;border:1px solid #335056;padding:24px;margin:0;border-radius:8px}h1{font-size:31px}section{margin-bottom:24px}h2{font-size:27px}p{margin:6px 0 0}svg{width:100%;margin-top:32px}aside{display:flex;align-items:center;justify-content:space-between;background:#1b2f33;margin-bottom:20px;padding:25px 35px;border-radius:8px}
`,
  `<nav><h2>목책</h2>인증 분석　 보안 정책　 구성원　 감사 로그<span></span>●　 서비스 정상</nav>
<main>${row(
    "<h1>로그인 통계</h1>",
    "<button>모든 워크스페이스　⌄</button><button>최근 7일　⌄</button>",
  )}
<aside>${["로그인 시도", "인증 성공률", "인증 실패", "잠긴 계정"]
    .map(
      (v, i) =>
        `<div>${v}<h2>${
          ["193,240건", "98.6%", "2,705건", "119개"][i]
        }</h2><p><b>${
          ["↑ 7.5%", "↑ 0.3%p", "↓ 6.1%", "↓ 4.3%"][i]
        }</b>　<small>지난주 대비</small></p></div>`,
    )
    .join("")}</aside>
<article><figure>${row(
    "<h3>인증 실패 추이</h3>",
    "<small>●　실패 건수</small>",
  )}
<svg viewBox="0 0 690 220"><g fill="#bdd0d7">${repeat(
    5,
    (i) =>
      `<text x="5" y="${18 + i * 41}">${500 - i * 50}</text><path d="M48 ${
        13 + i * 41
      }H680" stroke="#3c585e"/>`,
  )}${repeat(
    7,
    (i) => `<text x="${39 + 100 * i}" y="215">11/${10 + i}</text>`,
  )}</g><path d="M60 124L160 86L260 112L360 25L460 73L560 151L660 119" fill="none" stroke="#60decf" stroke-width="4"/></svg></figure>
<figure><h3>지역별 로그인 시도</h3><hr>${[
    "대한민국",
    "미국",
    "일본",
    "독일",
    "기타",
  ]
    .map((v, i) =>
      row(v, ["95,120", "42,310", "26,502", "18,114", "11,194"][i]),
    )
    .join("")}</figure></article></main>`,
);
add(
  "en",
  1160,
  760,
  `
body{background:#f2efe6;color:#252724;--accent:#264c44}main{text-align:center;width:720px;margin-top:28px}h1{font:700 98px Georgia}h2{font:italic bold 28px Georgia}svg{width:570px}button{border-radius:23px}small{font-family:Menlo}p{font-size:19px}article{margin:26px 0;display:flex;gap:16px;justify-content:center}article button{width:60px;height:60px;border-radius:100%;font:24px Georgia}footer{padding-top:10px;color:#495f55}
`,
  `<nav><h2>Stringsmith</h2>Online guitar tuner　　Metronome<span></span>Help　<button>440 Hz　⌄</button></nav>
<main>${row(
    "<button>Acoustic guitar　⌄</button>",
    "<button>Standard tuning　⌄</button>",
  )}
<svg viewBox="0 0 580 186"><g transform="translate(290 293)">${repeat(
    51,
    (i) =>
      `<path transform="rotate(${(i - 25) * 2.6})" d="M0 -271v${
        i % 5 ? 16 : 36
      }" stroke="${i == 25 ? "#018d55" : "#78756d"}" stroke-width="${
        i == 25 ? 6 : 2
      }"/>`,
  )}<path d="M0 -272L-8 0H8Z" transform="rotate(-14)" fill="#cd6029"/></g><text x="26" y="182">−50</text><text x="530" y="182">+50</text></svg>
<h1>A₂</h1><b style="color:#b85327">−11 cents　•　Tune up ↑</b><p>109.3 Hz</p><article>${[
    "E₂",
    "A₂",
    "D₃",
    "G₃",
    "B₃",
    "E₄",
  ]
    .map((s, i) => `<button class="${i === 1 ? "on" : ""}">${s}</button>`)
    .join("")}</article>
<button class=on>●　Stop listening</button><footer>Built-in microphone　 ·　 Pluck one string at a time</footer></main>`,
);
add(
  "en",
  1230,
  768,
  `
body{background:#202226;color:#eceef4;--accent:#735acb}nav{height:63px;background:#17171a}main{display:grid;grid-template-columns:238px 1fr}aside{background:#191b20;height:705px;padding:26px 18px}aside div{padding:12px 21px;margin:4px;border-radius:6px}aside div:nth-child(2){background:#40385e}article{padding:40px 65px;max-width:930px}h1{margin-bottom:11px}section{margin:20px 0}section button{background:#2f3138}p{background:#393548;padding:18px;border-radius:6px;font-size:15px}footer{text-align:right;margin-top:34px}
`,
  `<nav><h2>◉ Castboard</h2>　 /　 Preferences <span></span>Studio A　⌄</nav><main><aside>${[
    "General",
    "Stream",
    "Audio",
    "Video",
    "Shortcuts",
    "Accessibility",
    "Advanced",
  ]
    .map((v) => "<div>" + v + "</div>")
    .join("")}</aside>
<article><h1>Stream settings</h1><small>These changes will apply to your next broadcast.</small><hr>
${row("Service", "<button>Custom RTMP　　　　　 ⌄</button>")}
${row("Server URL", "<button>rtmp://media.example.org/live　　　　　</button>")}
${row(
  "Stream key",
  "<button>•••••••••••••••••••••••••••••••</button><button>Show</button>",
)}
<p>Keep your stream key private. Anyone with this key can broadcast to your channel.</p><hr>
${row(
  "Latency mode",
  "<button>Low latency　　　　　　 ⌄</button>",
)}☑　 Automatically reconnect after a network interruption
<footer><button>Cancel</button>　<button class=on>Save changes</button></footer></article></main>`,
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
