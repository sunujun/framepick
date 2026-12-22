// Run with node render.cjs after installing Playwright and Chromium.
// Each pair is rendered from the same content with one interaction changed.
const { chromium } = require("playwright");
const { join } = require("node:path");
const style = `
 *{box-sizing:border-box}body{margin:0;font:16px -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;color:#202a29;background:white}
 .row,.between{display:flex;align-items:center;gap:15px}.between{justify-content:space-between}
 button{background:none;color:inherit;font:inherit;border:0;padding:0}h1,h2,h3,p{margin:0}
 .veil{position:fixed;inset:0;display:grid;place-items:center;background:#111a277f}
 .toggle{border-radius:22px;padding:3px;width:41px;background:#c5ccd7}
 .toggle::before{content:"";background:white;display:block;width:18px;height:18px;border-radius:50%}
 .on{background:#6451ca}.on::before{margin-left:auto}
`;
function field(edit) {
  const photo = `<svg viewBox="0 0 708 216" width="100%" aria-label="Coastal landscape in blue and green">
 <rect width="708" height="216" fill="#d2e1d6"/><circle cx="456" cy="99" r="50" fill="#fff6d2"/>
 <path fill="#80b8b7" d="M0 113H708V216H0Z"/>
 <path fill="#57858e" d="M0 110L105 83L167 85L184 101L211 104L235 111L244 117H0Z M305 117L358 98L393 97L413 106L445 111L452 117Z"/>
 <path fill="#435e4b" d="M442 119L479 110L513 111L531 120Z"/><path fill="#2d665b" d="M708 51L611 72L594 88L540 97L518 117L452 125L422 137H708Z"/>
 <path fill="#225044" d="M0 61L55 84L106 92L177 150L224 160L232 174L303 183L333 216H0Z"/>
 <path fill="#9bb573" d="M708 114L596 135L546 163L481 173L414 209L366 216H708Z"/>
 <path d="M480 93H503V112H480ZM487 66V95H495V66" fill="#fffaf0" stroke="#634532" stroke-width="1.5"/><path d="M476 93L481 86H501L505 93Z M484 66L491 61L498 66Z" fill="#c76334"/>
 <path fill="#173a36" d="M708 156L607 179L571 208L506 216H708Z"/>
 ${Array.from(
   { length: 16 },
   (_, i) =>
     `<path d="M${260 + ((i * 83) % 130)} ${122 + i * 5}h${
       10 + ((i * 23) % 50)
     }" stroke="#b5d7be"/>`,
 ).join("")}
 </svg>`;
  return `<style>
 body{background:#fffef9;color:#233d34}
 header{height:70px;border-bottom:1px solid #deded4;padding:0 36px;font-size:15px}
 .logo{font:bold 25px Georgia;letter-spacing:-1.2px}small{color:#6a756c;font-size:14px}
 .btn{padding:11px 18px;border-radius:7px;background:#215948;color:#fff}
 article{margin:43px auto;width:708px}
 h1{font:49px Georgia;letter-spacing:-1.7px;margin:10px 0 13px}
 p{font:21px/1.6 Georgia;margin:15px 0}article svg{margin-top:22px}
 mark{background:#b6d4ef;color:inherit;border-right:2px solid #2977c7}
 nav{height:47px;border-bottom:1px solid #deded4;justify-content:center;font-size:15px;gap:23px!important}
 </style><header class="between"><div class="row"><span class="logo">Folio.</span> <small> / &nbsp; My stories &nbsp; / &nbsp; North to the headland</small></div>
 <div class="row">${
   edit
     ? '<small>Unsaved changes</small> &nbsp; Cancel <button class="btn">Save changes</button>'
     : '<small>Published May 18</small> &nbsp; Share <button class="btn">Edit story</button>'
 }</div></header>
 ${
   edit
     ? '<nav class="row">↶ &nbsp; ↷ <small>│</small> Paragraph &nbsp; ▾ <small>│</small> <b>B</b> <i>I</i> <u>U</u> <s>S</s> <small>│</small> Link &nbsp; Quote &nbsp; List &nbsp; + Image</nav>'
     : ""
 }
 <article><small style="letter-spacing:2px;color:#3d6e58">FIELD NOTES &nbsp; / &nbsp; 09</small>
 <h1>North to the headland</h1><small>By Kit Walker &nbsp; · &nbsp; 4 min read</small>
 ${photo}
 <p>At the edge of the village the road narrows to a track. A mile beyond the last stone house there’s a gap in the wall and a wooden sign pointing to the sea.</p>
 <p>We followed the ${
   edit ? "<mark>long sweep of the coast</mark>" : "long sweep of the coast"
 } until the lighthouse came into view. From here, the whole island seemed close enough to touch.</p>
 <p>There was no one else on the path that morning.</p></article>`;
}
function contacts(edit) {
  const names = [
    ["강희정", "나루상사 · 영업팀"],
    ["고성연", "모아물류 · 창고관리"],
    ["김유진", "동백출판 · 편집부"],
    ["문인수", "나루상사 · 배송팀"],
    ["박다연", "솔길서점 · 기획팀"],
    ["손서연", "너울서점 · 문화사업부"],
    ["유동진", "기린문고 · 총무팀"],
    ["이도현", "마루출판 · 제작팀"],
    ["장석진", "지구서점 · 영업팀"],
    ["조은하", "별빛물류 · 홍보팀"],
  ];
  return `<style>body{background:#11141a;color:#f3f4f9;padding:0 21px}
 header{margin:16px 0 32px;font-size:14px}
 h1{font-size:29px}section{background:#232830;border-radius:13px;padding:14px;color:#9fa8b3;margin:17px 0 21px}
 .name{padding:11px 0;border-bottom:1px solid #292e38}
 small{display:block;font-size:14px;color:#a2acba;margin-top:4px}
 .avatar{border-radius:50%;width:43px;height:43px;display:grid;place-items:center;font-size:17px;font-weight:bold}
 .veil{background:#0009;align-items:end}
 .sheet{width:100%;background:#20252f;padding:11px 21px 34px;border-radius:25px 25px 0 0}
 .sheet::before{content:"";display:block;width:42px;height:5px;border-radius:10px;background:#59616d;margin:0 auto 24px}
 .field{border:1px solid #424a58;padding:12px 14px 14px;border-radius:11px;margin-top:16px;font-size:18px}
 .field small{margin:0 0 6px;font-size:13px}
 </style><header class="between"><b>9:41</b><b>▮▮▮ &nbsp; 5G &nbsp; 92%</b></header>
 <div class="between"><h1>거래처 연락처</h1><b style="font-size:28px;color:#72b8ff">＋</b></div>
 <section><svg viewBox="0 0 20 20" width="17" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px"><circle cx="8" cy="8" r="6"/><path d="M12 12L18 18"/></svg> &nbsp; 이름, 회사, 전화번호 검색</section>
 <div class="between"><small>전체 28명</small><small>이름순 &nbsp; ⌄</small></div>
 ${names
   .map(
     ([n, g], i) =>
       `<div class="between name"><div class="row"><div class="avatar" style="background:${
         ["#674563", "#295574", "#64542f", "#255f57"][i % 4]
       }">${
         n[0]
       }</div><div><b>${n}</b><small>${g}</small></div></div><small>•••</small></div>`,
   )
   .join("")}
 ${
   edit
     ? `<div class="veil"><div class="sheet">
 <div class="between"><button>취소</button><h3>연락처 수정</h3><b style="color:#77beff">저장</b></div>
 <div class="field"><small>이름</small>김유진</div>
 <div class="field"><small>회사</small>동백출판</div>
 <div class="field"><small>부서</small>편집부</div>
 <div class="field" style="border:2px solid #77beff"><small style="color:#77beff">휴대전화</small>010-0000-048<span style="border-left:2px solid #77beff"></span></div>
 <div style="color:#77beff;margin-top:22px">＋ &nbsp;전화번호 추가</div>
 </div></div>`
     : ""
 }`;
}

function course(open) {
  return `<style>
 body{color:#241c38;background:#fff9ea}
 .wrap{margin:0 auto;width:1030px}
 header{padding:30px 0;border-bottom:1px solid #d9d3c3}nav{gap:34px!important}
 button{border-radius:40px;border:1.5px solid #241c38;padding:12px 23px;font-weight:600}
 .brand{font-size:29px;letter-spacing:-1px}
 main{height:504px}h1{font-size:70px;line-height:1.01;letter-spacing:-3.5px}
 p{margin:20px 0 28px;font-size:20px;line-height:1.45;color:#514660}
 .cta{background:#241c38;color:white;padding:17px 26px;font-size:17px}
 footer{background:#eddfed;padding:32px 0 42px;font-size:19px}
 .eyebrow{font-size:14px;letter-spacing:2px;font-weight:bold;color:#785183}
 .veil{background:#1913299c}
 form{background:white;border-radius:20px;padding:41px;width:422px;box-shadow:0 10px 56px #21143f4d;font-size:15px}
 h2{font-size:31px;letter-spacing:-1px}form p{font-size:16px;margin:8px 0 28px}
 label{display:block;margin-top:20px;font-weight:600}input{width:100%;background:white;border:1px solid #cbc6cf;padding:14px;margin-top:8px;border-radius:9px;font-size:16px}
 .link{color:#814684;font-weight:600}form button{width:100%;margin:24px 0}
 </style>
 <div class="wrap">
 <header class="between"><b class="brand">✳ Lingo Loft</b><nav class="row"><span>Courses</span><span>Teachers</span><span>Pricing</span><button>Sign in</button></nav></header>
 <main class="between"><section><div class="eyebrow" style="margin-bottom:20px">ONLINE SPANISH CLASSES</div><h1>Speak Spanish<br>from day one.</h1>
 <p>Start with real conversations in small groups.<br>Learn at your pace with a native speaker.</p>
 <button class="cta">Try a free class &nbsp; ↗</button>
 </section>
 <svg viewBox="0 0 460 398" width="460">
 <g transform="rotate(-8 167 131)"><path fill="#fda170" d="M123 24H222a96 96 0 0 1 0 192H122L63 270L71 204A96 96 0 0 1 123 24"/>
 <text x="64" y="140" font-size="75" font-family="Georgia" fill="#241c38">¡Hola!</text></g>
 <g transform="rotate(7 290 266)"><path d="M184 184H358Q433 184 433 255T380 334L388 392L316 338H184Q112 338 112 262T184 184" fill="#bcabe6"/>
 <text x="161" y="279" font-size="56" font-weight="bold" letter-spacing="-2" fill="#241c38">¿Qué tal?</text></g>
 <path d="M372 23Q372 73 318 78Q369 78 373 131Q377 79 428 78Q376 74 372 23" fill="#241c38"/>
 <path d="M74 309Q74 342 34 346Q73 346 75 386Q78 345 118 346Q77 343 74 309" fill="#659871"/>
 </svg></main>
 </div><footer><div class="wrap between"><b>Learn together</b> <span>01 &nbsp; Find a teacher</span><span>02 &nbsp; Pick a time</span><span>03 &nbsp; Join your group</span></div></footer>
 ${
   open
     ? `<div class="veil"><form><div class="between"><h2>Welcome back</h2><span style="font-size:25px">×</span></div>
 <p>Sign in to continue to your classes.</p>
 <label>Email address<input placeholder="name@example.com"></label>
 <label>Password<input type="password" placeholder="Enter your password"></label>
 <div style="margin-top:14px;text-align:right" class="link">Forgot password?</div>
 <button class="cta">Sign in</button>
 <div style="text-align:center">New to Lingo Loft? <span class="link">Create an account</span></div>
 </form></div>`
     : ""
 }`;
}
function schedule(open) {
  const classes = [
    [2, "14:00 드로잉", 0],
    [3, "18:30 판화", 1],
    [5, "11:00 유화", 2],
    [9, "14:00 드로잉", 0],
    [10, "18:30 판화", 1],
    [12, "11:00 유화", 2],
    [13, "15:30 크리틱", 3],
    [15, "19:00 특강", 3],
    [16, "14:00 드로잉", 0],
    [17, "18:30 판화", 1],
    [19, "11:00 유화", 2],
    [23, "14:00 드로잉", 0],
    [24, "18:30 판화", 1],
    [25, "16:00 전시 준비", 3],
    [26, "작품 전시", 3],
    [27, "작품 전시", 3],
    [30, "14:00 드로잉", 0],
  ];
  return `<style>
 body{color:#252636;background:white;font-size:15px}
 header{height:66px;border-bottom:1px solid #e4e4eb;padding:0 32px}
 nav{gap:32px!important}main{padding:23px 32px}h1{font-size:23px}
 button{border:1px solid #e0e0eb;border-radius:7px;padding:8px 14px;font-weight:500}
 .cal{margin-top:19px;display:grid;grid-template-columns:repeat(7,1fr);border-top:1px solid #dedee9;border-left:1px solid #dedee9}
 .cal>div{border-bottom:1px solid #dedee9;border-right:1px solid #dedee9;padding:10px}
 .cal>div:nth-child(7n+1){color:#c53e50}
 .day{height:99px}.dow{text-align:center;background:#f6f7fb;font-weight:600;color:#52576e}
 .event{padding:5px 8px;font-weight:500;border-radius:5px;background:var(--bg);color:var(--ink);font-size:14px;margin-top:6px}
 .t0{--bg:#eee8ff;--ink:#5337b4}.t1{--bg:#d4f5e8;--ink:#187454}.t2{--bg:#dceefe;--ink:#1b61a1}.t3{--bg:#ffedd8;--ink:#954808}
 .veil{background:#12152a6b;justify-items:end}
 aside{width:403px;height:100%;background:white;padding:30px;font-size:16px;box-shadow:-10px 0 45px #16192d22}
 aside h3{font-size:14px;color:#696e86;margin:30px 0 9px}
 aside .setting{height:65px;border-bottom:1px solid #ebeaf1}
 aside small{display:block;color:#737b8c;font-size:14px;margin-top:6px}
 </style>
 <header class="between"><nav class="row"><b style="color:#5640ac;font-size:23px;letter-spacing:-1px">그림공방</b>내 강의 <b style="color:#5640ac">수업 일정</b> 공지사항</nav><div class="row">도움말 <b>이하림 님</b></div></header>
 <main><div class="between"><div class="row"><h1>2026년 6월</h1><b style="font-size:22px">‹ &nbsp; ›</b> <button>오늘</button></div><div class="row"><button>월간 &nbsp; ⌄</button><button>알림 설정</button></div></div>
 <div class="cal">${"일월화수목금토"
   .split("")
   .map((s) => `<div class="dow">${s}</div>`)
   .join("")}
 ${Array.from(
   { length: 35 },
   (_, i) => `<div class="day">
 ${
   !i || i > 30
     ? `<span style="opacity:.4">${!i ? 31 : i - 30}</span>`
     : i === 9
       ? '<b style="border-radius:50%;background:#6451ca;color:white;padding:3px 7px">9</b>'
       : i
 }
 ${classes
   .filter(([d]) => d === i)
   .map(([, n, c]) => `<div class="event t${c}">${n}</div>`)
   .join("")}</div>`,
 ).join("")}</div></main>
 ${
   open
     ? `<div class="veil"><aside><div class="between"><h2>수업 알림 설정</h2><span style="font-size:27px">×</span></div><h3>수신 방법</h3>
 <div class="between setting">모바일 푸시 알림<div class="toggle on"></div></div>
 <div class="between setting">이메일 알림<div class="toggle"></div></div>
 <h3>알림 항목</h3>
 <div class="between setting">수업 시작 전 알림<button>30분 전 &nbsp; ⌄</button></div>
 <div class="between setting">일정 변경 안내<div class="toggle on"></div></div>
 <div class="between setting">주간 일정 요약<div class="toggle"></div></div>
 <h3>방해 금지</h3>
 <div class="between setting"><div>야간 알림 끄기<small>오후 10시부터 다음 날 오전 8시까지</small></div><div class="toggle on"></div></div>
 <small style="margin-top:27px">변경한 설정은 모든 수업에 바로 적용됩니다.</small>
 </aside></div>`
     : ""
 }`;
}
(async () => {
  const browser = await chromium.launch();
  try {
    let number = 0;
    for (const [render, width, height] of [
      [field, 1120, 890],
      [contacts, 414, 896],
      [course, 1180, 704],
      [schedule, 1120, 706],
    ]) {
      const page = await browser.newPage({
        viewport: { width, height },
        locale: "ko-KR",
        deviceScaleFactor: 1,
      });
      for (const active of [false, true]) {
        const id = String(++number).padStart(2, "0");
        await page.setContent(
          `<!doctype html><meta charset="utf-8"><style>${style}</style>${render(
            active,
          )}`,
        );
        const overflow = await page.evaluate(() =>
          Math.max(
            0,
            ...Array.from(
              document.querySelectorAll("*"),
              (el) => el.getBoundingClientRect().right - innerWidth,
            ),
          ),
        );
        if (overflow > 1)
          throw new Error("Horizontal overflow in " + id + ": " + overflow);
        await page.screenshot({ path: join(__dirname, id + ".png") });
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
