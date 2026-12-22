/* Run from framepick with Playwright installed:
   node tests/unseen/render.cjs
   cases.json contains human labels fixed before evaluation. Never embed those in the PNGs.
*/
const { chromium } = require("playwright");
const { mkdir } = require("node:fs/promises");
const { resolve } = require("node:path");
const output = resolve(__dirname, "../../artifacts/unseen");
const views = [];
function add(width, height, color, body, css = "") {
  views.push({
    width,
    height,
    html: `<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{--a:${color};margin:0;color:#1b2332;background:#f6f7fa;font:16px/1.5 Arial,"Apple SD Gothic Neo",sans-serif}
    h1,h2,h3,p{margin:0}h1{font-size:32px;letter-spacing:-1px}small,.dim{opacity:.65}
    article{background:#fff;padding:24px;border:1px solid #1b233217;border-radius:16px}
    main{padding:30px}header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:16px}
    header,footer{padding:16px 24px;background:#fff}footer{position:absolute;bottom:0;width:100%}
    button{font:inherit;font-weight:600;padding:10px 18px;border:0;background:var(--a);color:white;border-radius:8px}
    .field{padding:12px;border:1px solid #bcc2cf;border-radius:7px;margin:6px 0 18px;min-height:48px;background:white}
    hr{border:none;border-top:1px solid #848da530;margin:18px 0}.accent{color:var(--a)}
    ${css}</style>${body}`,
  });
}
const map = (list, fn) => list.map(fn).join("");
const row = (a, b) => `<div class="row"><span>${a}</span><span>${b}</span></div>`;
const field = (a, b) => `<small>${a}</small><div class="field">${b}</div>`;
const bars = (values) =>
  `<div style="display:flex;height:160px;align-items:end;gap:6px">${map(values, (v) => `<div style="background:var(--a);height:${v}%;border-radius:4px 4px 0 0;flex:1"></div>`)}</div>`;

add(
  390,
  844,
  "#126339",
  `<header>〈 <b>배송 조회</b> ···</header>
  <main><small>운송장　9620 1428 1150　⧉</small><h1>곧 도착해요</h1>오늘 오후 2시 ~ 4시 도착 예정</main>
  <article>${row("<b>마포구 성산동</b>", "문 앞")}<small>김*연 님　·　소형 상자 1개</small></article>
  <article><h3>이동 경로</h3><hr>
  ${map(
    [
      ["배송 출발", "마포 집배점", "09:24"],
      ["배송지 도착", "마포 집배점", "06:10"],
      ["간선 하차", "서울 서부", "03:38"],
      ["상품 인수", "청주 북부", "어제 18:25"],
    ],
    ([a, b, c], i) =>
      `<section class="${i ? "dim" : "accent"}">${row(`●　<b>${a}</b>`, `<small>${c}</small>`)}<small>　　 ${b}</small></section>`,
  )}</article>
  <footer><button style="width:100%">배송 기사님께 연락하기</button></footer>`,
  `body{background:#f3f5f1}main{background:#d5f5ba;padding:32px 23px}h1{margin:10px 0}article{margin:14px}section{margin:22px 0}`,
);

add(
  1330,
  822,
  "#5b42d5",
  `<header><b>◫　Letterkit　 / 　October issue</b><span class="dim">All changes saved　 ↶　 ↷</span><span>Send a test　　 <button>Schedule →</button></span></header>
<div style="display:grid;grid-template-columns:225px auto 290px;height:740px">
<aside><b>Content blocks</b><hr>${map(["＋　Heading", "▣　Image", "≡　Paragraph", "◉　Button", "―　Divider", "✉　Footer"], (v) => `<div class="field">${v}</div>`)}<hr>Audience<br>Activity<br>Reports<br>Account</aside>
<main><center>Desktop　　 <span class="dim">Mobile</span></center>
<article><small>THE STUDIO 　 / 　 NO. 17</small><h1>In good company</h1>
<div style="height:185px;background:repeating-radial-gradient(circle at 25% 100%,#fca66d 0 36px,#d94439 36px 74px,#453138 74px 111px,#ffdbbd 111px 148px)"></div>
<p>Join us on Saturday as we open the doors to our new workshop. Meet the artists and take home a limited print.</p>
<button>Reserve a seat</button></article></main>
<aside><b>Block　　 <span class="dim">Styles</span></b><hr><h3>Paragraph</h3><br>
<div class="field"><b>B　　 </b><i>I　　 </i><u>U</u>　　 ≡ <hr>Join us on Saturday as we open the doors to our new workshop. Meet the artists and take home a limited print.</div>${field("Typeface", "Georgia　　　　　　　 ⌄")}${field("Size", "20 px　　　　　　　　⌄")}${field("Text color", "◼　#282423")}</aside></div>`,
  `aside{padding:22px;background:white;line-height:1.8}article{margin:20px auto;border-radius:0;max-width:540px;padding:40px;background:#fffaf1;font:20px/1.5 Georgia}article h1{font-size:44px;margin:12px 0}article p{border:2px solid var(--a);padding:8px;margin:18px -8px}article button{background:#282423}`,
);

add(
  375,
  832,
  "#ffa94c",
  `<header>☰　 <b>Length</b>　 ↺</header>
<main>${row("FROM", "Miles　⌄")}<h1 class="accent">12.5</h1><hr>${row("TO", "Kilometers　⌄")}<h1>20.1168</h1><small>1 mi = 1.609344 km</small></main>
<section>${map("C ⇅ ± ⌫ 7 8 9 ÷ 4 5 6 × 1 2 3 − 0 . = +".split(" "), (k) => `<button>${k}</button>`)}</section>`,
  `body,header{background:#121317;color:white}h1{text-align:right;font-weight:400;font-size:56px}section{padding:15px;display:grid;grid-template-columns:repeat(4,1fr);gap:9px}button{border-radius:44px;background:#292b30;height:72px;font-size:26px}button:nth-child(4n),button:nth-child(-n+4){color:var(--a)}button:nth-child(19){background:var(--a);color:black}`,
);

add(
  1260,
  840,
  "#145ad3",
  `<header><b>●　파랑 상점</b><span>홈　　 주문　　 상품　　 <b class="accent">매출 분석</b>　　 매장 관리　　 내 계정</span>정서윤 님</header>
<main>${row("<h1>전체 매장 실적</h1>", "최근 14일　⌄　　 <button>보고서 받기</button>")}<br>
<div class="row">${map(
    [
      ["총매출", "₩82,951,000", "12.6"],
      ["결제 건수", "4,131건", "8.3"],
      ["방문 고객", "12,405명", "5.1"],
      ["구매 전환율", "33.3%", "2.7"],
    ],
    ([a, b, c]) =>
      `<article>${a}<h1>${b}</h1><small>이전 기간 대비　<b class="accent">↑ ${c}%</b></small></article>`,
  )}</div>
<br><div class="row"><article style="flex:2">${row("<h3>일별 매출</h3>", "단위　만원")}<br>${bars([46, 35, 62, 57, 69, 81, 54, 47, 68, 60, 78, 82, 98, 76])}${row("10.01", "10.14")}</article>
<article><h3>유입 경로</h3>${map(
    [
      ["직접 방문", 49],
      ["검색", 28],
      ["소셜 미디어", 15],
      ["기타", 8],
    ],
    ([a, b]) =>
      `<br>${row(a, `<b>${b}%</b>`)}<div style="width:${b}%;height:4px;background:#15b293"></div>`,
  )}</article></div>
<br><article><h3>매장별 매출</h3><hr>${row("01　성수점　　 ₩22,813,600", "02　신촌점　　 ₩19,420,000　　　03　여의도점　　 ₩17,510,000")}</article></main>`,
  `article{flex:1}header{padding:18px 36px}article h1{margin:6px 0}`,
);

add(
  414,
  880,
  "#c04746",
  `<header>‹　 <b>金沢　 2名・1泊</b>　　 ☷</header>
<main>${row("11月8日 → 11月9日", "日付を変更")}<hr>${row("<b>32 件の宿</b>", "おすすめ順 ⌄")}
${map(
  [
    ["木の葉旅館", "4.9", "17,300", "#7a9476"],
    ["ホテル 月と海", "4.7", "13,520", "#7ca6bf"],
    ["灯りの家", "4.8", "21,200", "#ce997f"],
    ["北町の宿", "4.6", "12,080", "#b6ae90"],
  ],
  ([a, b, c, d]) =>
    `<section><div style="background:linear-gradient(150deg,transparent 50%,${d} 50%),radial-gradient(circle at 36% 30%,#feecbf 0 16px,transparent 17px),#e4dcce">♡</div><aside><b>${a}</b><p>★ ${b}　<span class="dim">朝食付き</span></p><br><b>¥${c}</b> <small> / 泊</small></aside></section>`,
)}</main>
<footer>　 探す　　 お気に入り　　 予約　　 自分　</footer>`,
  `body{background:white}main{padding:12px 20px}section{display:flex;gap:19px;padding:21px 0;border-bottom:1px solid #ddd}section div{width:138px;height:117px;border-radius:10px;font-size:28px;color:white;padding-left:9px}section p{font-size:14px;margin-top:4px}section b{font-size:18px}`,
);

add(
  1100,
  720,
  "#243945",
  `<section><b>❖　Nordhavn</b><h1>Votre espace<br>de travail.</h1></section>
<main><h2>Bon retour</h2><p>Accédez à votre compte professionnel.</p><br>
${field("Adresse e-mail", "camille@example.test")}${field("Mot de passe", "●●●●●●●●●●")}<small>Mot de passe oublié ?</small><br><br><button>Continuer</button><hr><button style="background:white;color:#243945;border:1px solid">Utiliser une clé de sécurité</button></main>`,
  `body{background:white;display:flex;align-items:center;gap:62px}section{background:radial-gradient(circle at 100% 100%,#9bcac1 0 32%,#416f6c 32% 48%,#243945 48%);padding:60px;color:white;width:48%;height:720px}h1{font:54px Georgia;margin-top:130px}button{width:100%}main{width:430px}h2{font-size:32px}p{color:#567}`,
);
add(
  393,
  886,
  "#c0ef5e",
  `<header>〈　　 <b>Morning run</b>　　 ···</header>
<main><small>Tuesday, 14 April　·　06:32 AM</small><h1>5.02 <small>km</small></h1>
${row("Time<br><b>26:41</b>", "Pace<br><b>5:19 /km</b>")}<hr>
${row("Heart rate", "153 bpm")}${bars([25, 32, 56, 62, 63, 70, 75, 68, 83, 78, 70, 82, 89, 92, 73, 71, 60, 66, 64, 50, 42, 31])}${row("0:00", "26:41")}<hr><h3>Splits</h3>
${map(["5:29", "5:24", "5:09", "5:21", "5:12"], (p, i) => row(`${i + 1} km`, `${p}　　 ${[134, 151, 154, 163, 165][i]} bpm`))}</main><footer>View route　 <button>Share run</button></footer>`,
  `body,header,footer{color:white;background:#171823}h1{color:var(--a);font-size:58px}b{font-size:20px}button{color:#111}main>.row{margin:9px 0}`,
);

add(
  1250,
  780,
  "#504acf",
  `<header><b>☰　　 Tiempo</b> <span>Hoy　　　 ‹　　 ›　　　 <b>Marzo 2026</b></span> <span>Semana　⌄　　 <button>＋ Crear</button></span></header>
<section>${map(["GMT−3", "Lun 9", "Mar 10", "Mié 11", "Jue 12", "Vie 13", "Sáb 14", "Dom 15"], (a) => `<div>${a}</div>`)}
${map(
  Array.from({ length: 9 }, (_, i) => i + 9),
  (h) => `<div>${h}:00</div>${"<div></div>".repeat(7)}`,
)}
${map(
  [
    [0, 1, "Reunión", 1],
    [1, 4, "Almuerzo", 1],
    [2, 2, "Diseño", 2],
    [3, 0, "Yoga", 1],
    [3, 6, "Café", 1],
    [4, 3, "Proyecto", 2],
    [5, 5, "Pádel", 2],
  ],
  ([d, t, a, n]) =>
    `<aside style="left:${(d + 1) * 150 + 3}px;top:${(t + 1) * 66 + 3}px;height:${n * 66 - 6}px;background:${["#dadcfb", "#a0ecdd", "#ffd7a3"][d % 3]}">${a}<br>${t + 9}:00</aside>`,
)}</section>`,
  `body{background:white}section{display:grid;grid-template-columns:repeat(8,150px);position:relative;margin:18px}section div{height:66px;text-align:center;border:1px solid #f0f0f4;padding:10px}aside{position:absolute;width:144px;padding:6px;font-size:14px;border-radius:6px}`,
);

add(
  402,
  856,
  "#36875e",
  `<header>〈　　 <b>알림 및 소리</b>　　　</header>
<main>${map(
    [
      ["메시지", ["다이렉트 메시지", "나를 언급한 글", "새로운 답글"]],
      ["소리와 진동", ["수신음", "진동"]],
      ["방해 금지", ["매일 반복", "시작 시간", "종료 시간"]],
    ],
    ([a, b]) =>
      `<h3>${a}</h3><article>${map(b, (v, i) => row(v, v.includes("시간") ? (i === 1 ? "22:00　〉" : "08:00　〉") : `<i class="${i === 1 ? "off" : ""}"></i>`))}</article>`,
  )}<small>방해 금지 시간 동안 푸시 알림을 잠시 멈춥니다.</small></main>`,
  `main{padding:18px}article{padding:0 16px;margin:8px 0 22px}.row{height:58px;border-bottom:1px solid #eee}i{background:var(--a);border-radius:20px;padding:3px;width:46px}i:after{content:"";display:block;width:22px;height:22px;border-radius:50%;background:white;margin-left:auto}.off{background:#bcc1ca}.off:after{margin-left:0}`,
);

add(
  1320,
  760,
  "#141419",
  `<header><h2>◉　Echoform</h2><span>Features　　 Pricing　　 Learn　　 My account</span><button>Try free ↗</button></header>
<main><section><h1>Big sound.<br>Small setup.</h1><p>Record, mix and publish a podcast from your browser. Invite guests anywhere in the world.</p><button>Start recording for free　→</button>　　 Watch demo</section>
<aside>${map(
    Array.from({ length: 33 }, (_, i) =>
      Math.round(40 + 340 * Math.sin(i * 0.24) ** 2 * Math.cos(i * 0.33) ** 2),
    ),
    (h) => `<i style="height:${h}px"></i>`,
  )}</aside></main>
<center>UNLIMITED GUESTS　　　　 ✳　　　　 STUDIO QUALITY　　　　 ✳　　　　 NO DOWNLOADS</center>`,
  `body,header{background:#ffe6e3}header{padding:24px 65px;border-bottom:1px solid}button{border-radius:80px;padding:14px 28px}main{display:flex;align-items:center;padding:60px 70px;gap:50px}section{width:580px}h1{font-size:97px;line-height:1;letter-spacing:-6px}p{font-size:22px;margin:30px 0;width:460px}aside{display:flex;justify-content:center;align-items:center;background:#fc5d36;flex:1;height:465px;border-radius:50%;gap:4px}i{background:#29132a;width:9px;border-radius:20px}`,
);

add(
  1270,
  790,
  "#13514c",
  `<aside><h2>▲　Valor</h2><hr>Overview<br>Banking<br><b>Invoices</b><br>Clients<br>Reports<hr>Billing<br>Preferences</aside>
<main>${row("<h1>Invoices</h1>", "<button>＋ New invoice</button>")}<hr>
${row("Unpaid　<b>$14,067</b>", "Overdue　<b>$1,846</b>　　　 Paid this month　<b>$53,069</b>")}<hr>
${row('<div class="field">Search by name or number　　　　　　　　　</div>', "Status　⌄　　 Export selected")}
${row("□　　 Number　　　　　 Client", "Due date　　　　 Amount　　　　 Status　　　　")}
${map(["Aster Ltd", "Roadline", "Fjord Cafe", "Album Inc", "Oriole", "Maya Air", "Atlas Ltd", "Earlybird"], (a, i) => `<section>${row(`□　　 INV-0${731 - i}　　　　 ${a}`, `Oct ${10 + i}, 2026　　　 $${210 + i * 47}.00　　　 <b>${["Paid", "Sent", "Late"][i % 3]}</b>　　 ···`)}</section>`)}</main>`,
  `aside{background:#153c39;color:white;width:226px;height:100vh;padding:32px;line-height:3;float:left}main{margin-left:228px}section{border-top:1px solid #ddd;padding:14px;background:white}section b{color:#236960;background:#ddf4ec;padding:5px 10px;border-radius:6px}section:nth-child(4n) b{background:#f7ebce;color:#74501c}`,
);

add(
  390,
  844,
  "#715acc",
  `<header>취소　 <b>예약 변경</b>　 <b class="accent">저장</b></header>
<main><h2>도자기 원데이 클래스</h2><small>예약 번호　BR-5018</small><hr>
${field("공방", "성수 스튜디오　　　　　　　　 ⌄")}${field("방문 날짜", "2026년 11월 14일 (토)　　　〉")}${field("시작 시간", "오후 2:30　　　　　　　　　 ⌄")}${row("참여 인원", "⊖　　 2명　　 ⊕")}<br>
${field("공방에 남길 메모", "물레 체험을 원합니다.<br><br><br>")}
${row("<small>예약 변경 수수료</small>", "0원")}</main>`,
  `body{background:white}header{border-bottom:1px solid #ddd}.field{padding:16px}small{font-weight:bold}`,
);

(async () => {
  if (views.length !== 12) throw Error("Missing view");
  await mkdir(output, { recursive: true });
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ offline: true });
    for (const [i, { width, height, html }] of views.entries()) {
      const id = String(i + 1).padStart(2, "0");
      await page.setViewportSize({ width, height });
      await page.setContent(html);
      const overflow = await page.evaluate(() => {
        const footer = document.querySelector("footer");
        return [
          document.documentElement.scrollWidth - innerWidth,
          document.documentElement.scrollHeight - innerHeight,
          footer
            ? footer.previousElementSibling.getBoundingClientRect().bottom - footer.offsetTop
            : 0,
        ];
      });
      if (overflow.some((v) => v > 0)) throw Error(`Unexpected overflow in ${id}`);
      await page.screenshot({ path: resolve(output, `${id}.png`) });
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
