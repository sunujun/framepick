// node tests/fresh/desktop/render.cjs [output-directory]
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
  1150,
  768,
  `
body{background:#f8f6ef}nav{border-bottom:2px solid}nav b{font:900 italic 36px Georgia}
main{max-width:728px;padding-top:54px}h1{font:700 45px "AppleMyungjo",serif;margin:16px 0 26px}p{font:19px/1.85 "AppleMyungjo",serif;margin:17px 0}
strong{color:#b44023}button{border-radius:20px}`,
  `
<nav><b>Paper & Ink.</b><span></span>에세이　 인터뷰　 새로 나온 책　 구독 안내<button>내 서재</button></nav>
<main><strong>에세이　/　책을 짓는 사람들　 06</strong><h1>편집자의 책상 위에는 무엇이 있을까</h1>
${row(
  "한이수　 <small>2026년 8월 14일　·　6분 분량</small>",
  "<button>♡ 저장</button><button>공유 ↗</button>",
)}
<hr><p>교정지를 펼치고 빨간 펜을 집어 든다. 내 책상 위에는 언제나 두 개의 펜이 놓여 있다. 하나는 글자를 고칠 때, 다른 하나는 남겨 두고 싶은 문장에 선을 그을 때 쓴다.</p>
<p>처음 출판사에 들어갔을 때는 편집이란 결국 무엇인가를 바꾸는 일이라고 생각했다. 더 선명한 제목을 찾고, 불필요한 말들을 덜어 내고, 문단들의 순서를 조정하는 일. 하지만 가끔은 누구의 손도 타지 않은 첫 문장이 가장 좋았다.</p>
<h2>매일 아침, 다시 첫 장부터</h2><p>지난밤 읽던 원고를 아침에 다시 꺼내면 다른 목소리가 들린다. 전날 눈에 들어오지 않던 글자들이 하나씩 모습을 드러낸다. 그럴 때면 나는 두 번째 펜을 꺼낸다.</p></main>`,
);
add(
  "en",
  1250,
  740,
  `
body{background:#1a1e26;color:#b3bfd7;font-size:15px;--accent:#3568ad}nav{height:60px;background:#212834}main{display:grid;grid-template-columns:254px auto;height:650px}aside{background:#161b22;line-height:2.2;padding:20px}
header{padding:14px;border-bottom:1px solid #8998b43b}pre{font:19px/1.65 Menlo;margin:0;color:#d3dae7}i{color:#60718a;padding:0 36px;font-style:normal}b{color:#9ae8cd}pre em{color:#cb91ff;font-style:normal}pre u{color:#85b9ff;text-decoration:none}pre:nth-child(11){background:#2b3546}footer{background:#27477a;color:white;padding:4px 24px;text-align:right}
`,
  `<nav><b>◈ Loom IDE</b>File　 Edit　 View　 Run<span></span>music-tools　 /　 main <span></span>▷ Run <button class="on">Save file</button></nav><main><aside>EXPLORER <hr>▾　 music-tools<br>　▸　docs<br>　▾　src<br>　　　main.py<br>　　　<b>scales.py　 ●</b><br>　　　types.py<br>　▸　tests<br>　LICENSE<br>　README.md</aside><article><header>　<b>scales.py　●</b>　　 main.py　×</header><header>src　›　scales.py　›　degrees</header><br>${[
    "<em>from</em> math <em>import</em> log2",
    "",
    "A4 = <u>440</u>",
    "",
    "",
    "<em>def</em> <b>degrees</b>(hz: float) -> float:",
    "    <em>if</em> hz <= <u>0</u>:",
    "        <em>raise</em> ValueError(<b>'Expected hz > 0'</b>)",
    "    <em>return</em> <u>12</u> * log2(hz / A4)",
    "",
    "",
    "print(degrees(<u>880</u>))",
    "",
    "",
    "",
  ]
    .map(
      (l, i) =>
        `<pre><i>${String(i + 1).padStart(2)}</i>${l}${
          i === 7 ? '<b style="border-right:2px solid white"></b>' : ""
        }</pre>`,
    )
    .join(
      "",
    )}</article></main><footer>Ln 8, Col 42　　Spaces 4　　UTF-8　　Python</footer>`,
);
add(
  "ko",
  1280,
  780,
  `
body{--accent:#6349db}main{display:grid;grid-template-columns:220px 1fr 286px}aside{padding:23px}aside div{padding:12px 8px}figure{background:#dedfe4;margin:0;padding:55px 0}article{background:radial-gradient(circle at 82% 59%,#f38cc3 0 23%,transparent 23.4%),#224723;width:410px;height:570px;margin:auto;color:#eafd83;padding:32px;position:relative}
h1{position:relative;outline:2px solid #7f64ff;font:bold 66px/1 Georgia;letter-spacing:-5px;margin:32px 0 250px}h1:before,h1:after{content:"";position:absolute;width:9px;height:9px;border:2px solid #754aff;background:white;top:-7px;left:-7px}h1:after{left:auto;right:-7px;top:auto;bottom:-7px}aside button{margin:6px 0}
`,
  `<nav><b>특판 스튜디오</b>　↶　↷<span></span>여름 포스터　 /　 3쪽<span></span>변경 내용 저장됨<button class=on>내보내기 ↗</button></nav><main><aside><b>레이어　＋</b><hr><div style="background:#e8e5fa">T　 Gardeners</div><div>T　 OPEN STUDIO</div><div>T　 Sunday 16</div><div>◯　 원</div><div>▨　 배경</div></aside><figure><article>OPEN STUDIO　 /　 06<h1>Gardeners</h1>Sunday 16　—　10AM<br>South Glasshouse</article></figure><aside><b>텍스트</b>　 효과　 정렬<hr>글꼴<br><button>Georgia　　　　　　 ⌄</button><br><button>Bold　　　 ⌄</button> <button>66　⌄</button><hr>글자색　 <button style="background:#eafd83">　</button>　#EAFD83<hr>자간 <button>−5</button>　행간 <button>1.0</button><hr>위치<br><button>X　32</button>　<button>Y　88</button><br><button>W 346</button>　<button>H　66</button></aside></main>`,
);
add(
  "en",
  1330,
  795,
  `
main{max-width:1180px;margin:32px auto}h1{margin-bottom:24px}nav{background:#1e1c1c;color:white}article{display:grid;gap:24px;grid-template-columns:repeat(5,1fr);margin:22px auto}figure{margin:0}div{height:179px;padding:14px;color:white;font:italic 28px Georgia;margin-bottom:10px;overflow:hidden}div:after{display:block;content:"";width:150px;height:150px;border-radius:100%;background:repeating-radial-gradient(#151515 0 3px,#323232 4px 5px);margin-left:34px}
`,
  `<nav><h2>◎ Side B</h2>Shop　 New arrivals　 Sell records<span></span><button>⌕　Ambient　　　　　　　　　×</button>Bag (0)</nav><main><h1>Records for “Ambient”　<small>93 results</small></h1>${row(
    "<button>Vinyl ×</button><button>Genre ⌄</button><button>Price ⌄</button><button>Year ⌄</button>",
    "Sort by <button>Relevance ⌄</button>",
  )}<article>${[
    "Nocturne",
    "Underwater",
    "Blues",
    "Gale",
    "Salt Flats",
    "Afterlight",
    "Quiet",
    "Glaze",
    "12:40",
    "Loft",
  ]
    .map(
      (title, i) =>
        `<figure><div style="background:hsl(${
          i * 67
        } 35% 43%)">${title}</div>${row(
          "<b>" + title + "</b>",
          "$" + (20 + 3 * i),
        )}<small>${
          ["M. Reed", "Fine Tones", "Maui", "Hill Co.", "Bryne"][i % 5]
        }　·　${1998 + i}　LP</small></figure>`,
    )
    .join("")}</article></main>`,
);

add(
  "ko",
  1366,
  768,
  `
body{color:#2b204a;background:#fffaef;--accent:#6138d8}button{border-radius:34px}nav{height:85px}h2{color:#653fd3}main{display:grid;grid-template-columns:1.18fr 1fr;align-items:center;padding:50px 7%}h1{font-size:64px;letter-spacing:-3px;margin:16px 0 24px}p{font-size:20px;margin-bottom:34px}main button{font-size:20px;font-weight:bold;padding:17px 33px}footer{background:#ede6ff;padding:35px 8%;text-align:center;font-size:19px}
`,
  `<nav><h2>△○　네모수학</h2><span></span>수업 소개　 커리큘럼　 학부모 후기　 자주 묻는 질문 <span></span>로그인<button class=on>무료 수업 신청</button></nav>
<main><article><b>초등 1–4학년을 위한 온라인 수학 교실</b><h1>놀다 보면 어느새<br>수학이 쉬워져요.</h1><p>도형을 옮기고 퍼즐을 풀며 원리를 발견해요.<br>선생님과 함께하는 주 2회 소그룹 수업.</p><button class=on>첫 수업 무료로 체험하기　→</button></article>
<svg viewBox="0 0 530 460"><g transform="rotate(10 260 230)"><rect x="60" y="55" width="220" height="220" rx="44" fill="#9672ff"/><circle cx="348" cy="253" r="149" fill="#ffc63b"/><path d="M25 390L149 165L280 390Z" fill="#ff795f"/>
${[
  [172, 132],
  [345, 245],
  [150, 312],
]
  .map(
    ([x, y]) =>
      `<g transform="translate(${x} ${y})" fill="#2b204a"><ellipse rx="7" ry="14" cx="-22"/><ellipse rx="7" ry="14" cx="22"/><path d="M-20 24q20 30 40 0" stroke-width="6" stroke="#2b204a" fill="none"/></g>`,
  )
  .join("")}</g></svg>
</main><footer>누적 수업 <b>28,500회</b>　　　　평균 만족도 <b>4.9 / 5</b>　　　　선생님 한 분당 <b>최대 4명</b></footer>`,
);
add(
  "en",
  1160,
  745,
  `
body{background:#143330;color:#122d23;--accent:#135948}nav{color:#fafaf0;border:0}main{background:#fffef7;max-width:510px;padding:45px 48px;border-radius:14px;margin-top:30px}h1{margin:18px 0}section{gap:10px;margin:32px 0}div{flex:1;border:1px solid #b5b8ad;border-radius:8px;text-align:center;height:68px;line-height:64px;font-size:30px}button{width:100%;font-weight:620;height:52px}u{color:#135948}footer{color:white;text-align:center;margin-top:45px}`,
  `<nav><h2>↟ Fir &amp; Pine</h2><span></span>Help center ↗</nav><main><small>ACCOUNT ACCESS　　 2 / 2</small><h1>Check your email</h1>
<p>Enter the six-digit sign-in code we sent to<br><b>alex@example.org</b> to continue.</p><section><div>4</div><div>7</div><div>0</div><div style="border:2px solid #135948">│</div><div></div><div></div></section><button class=on>Verify and sign in</button><br><br>Didn't get a code?　 <u>Resend in 0:24</u><hr><u>← Use a different email address</u></main><footer><small>Terms　 ·　 Privacy</small></footer>`,
);
add(
  "ko",
  1370,
  800,
  `
body{background:#f4f6fa;color:#222d49;--accent:#245ae5}nav,figure,article{background:white}nav h2{color:#245ae5}main{max-width:1200px;margin:36px auto}figure,article{margin:0;padding:24px;border-radius:12px;flex:1}main section{margin-bottom:22px}h1{margin:10px 0}b{color:#158450}article{height:372px}article div{border-radius:12px;background:#e9eef9;margin:7px 0 20px}article div:before{content:'';display:block;width:var(--w);background:#3568e9;height:12px;border-radius:12px}
`,
  `<nav><h2>온결미술관　/　통계</h2>　방문 분석　 예매 현황　 매출　 보고서<span></span>운영팀　 ⌄</nav><main>
${row(
  "<h1>관람객 현황</h1>",
  "<button>모든 전시관　⌄</button><button>이번 주　⌄</button><button class=on>내려받기</button>",
)}
<section>${["관람객 수", "신규 회원", "평균 관람 시간", "재방문율"]
    .map(
      (title, i) =>
        `<figure>${title}<h1>${
          ["18,320명", "420명", "57분", "28%"][i]
        }</h1><small>지난주 대비　</small><b>↑ ${
          [13, 5, 12, 7][i]
        }%</b></figure>`,
    )
    .join(
      "",
    )}</section><section><article style="flex:1.9"><h3>요일별 방문 추이</h3><br><svg viewBox="0 0 690 255">${[
    2, 3, 1, 5, 4, 7, 6,
  ]
    .map(
      (v, i) =>
        `<rect x="${i * 98 + 11}" y="${211 - v * 28}" rx="4" height="${
          v * 28
        }" width="73" fill="${i === 5 ? "#245ae5" : "#99b6ff"}"/><text x="${
          i * 98 + 23
        }" y="238">${i + 8}일 (${"월화수목금토일"[i]})</text><text x="${
          i * 98 + 30
        }" y="${205 - v * 28}">${
          [1540, 2110, 960, 3340, 2620, 4100, 3650][i]
        }</text>`,
    )
    .join("")}</svg></article><article><h3>전시별 관람 비중</h3><br>${[
    "고요한 선",
    "서울의 표정",
    "빛과 물",
    "상설전",
  ]
    .map(
      (t, i) =>
        t +
        "　　　 " +
        [40, 31, 19, 10][i] +
        "%<div style='--w:" +
        [100, 77, 48, 25][i] +
        "%'></div>",
    )
    .join("")}</article></section></main>`,
);
add(
  "ko",
  1280,
  830,
  `
body{background:#19191b;color:white;--accent:#fad464;--on:#15151a}nav h2{color:#fad464}main{width:1190px;margin:22px auto}article{display:grid;grid-template-columns:repeat(7,1fr);margin-top:22px}div{border:1px solid #343439;height:114px;padding:8px;color:#bbb}p{color:#aad7de;background:#233e42;margin:5px 0;border-radius:4px;font-size:14px;padding:3px 4px}p+p{background:#472e3f;color:#fcb4d6}b{padding:6px 10px}div:nth-child(23){color:#ffd361;outline:2px solid}
`,
  `<nav><h2>극장 녹음</h2>상영 시간표　 기획전　 상영작　 극장 안내<span></span>예매 조회</nav><main>
${row(
  "<button>‹</button><h1>2026년 6월</h1><button>›</button><button>오늘</button>",
  "<button>전체 상영관　⌄</button><button class=on>월간</button>주간",
)}
<article>${Array.from("월화수목금토일", (s) => "<b>" + s + "</b>").join(
    "",
  )}${repeat(35, (i) =>
    i >= 30
      ? "<div></div>"
      : `<div>${i + 1}${
          i % 7 === 0
            ? "<small>　휴관</small>"
            : "<p>14:30　" +
              ["설산", "여름 편지", "중력", "라일락"][i % 4] +
              "</p>" +
              (i % 3 ? "<p>19:00　" + ["정류장", "은하수"][i % 2] + "</p>" : "")
        }</div>`,
  )}</article></main>`,
);

add(
  "en",
  1150,
  762,
  `
body{color:#323442;background:#f4f4fa}nav{background:white}main{display:grid;grid-template-columns:269px 1fr;gap:51px}aside{background:#eaeaf0;height:688px;padding:27px 15px}aside div{padding:12px 22px}aside div:nth-child(4){color:#4130ad;background:#dcdaf3;font-weight:600;border-radius:25px}article{max-width:718px;padding-top:46px}h1{margin-bottom:14px}figure{background:white;margin:18px 0 36px;padding:0 20px;border-radius:12px}section{padding:16px;border-bottom:1px solid #8883}i{width:47px;border-radius:22px;background:#b7bbcf;padding:3px}i:before{content:'';background:white;display:block;width:18px;height:18px;border-radius:50%}i.active{background:#5742d0}i.active:before{margin-left:auto}
`,
  `<nav><h2>Sphere　 <small>Browser settings</small></h2><span></span><button>⌕　Search preferences　　　　　　　　　　　　</button></nav>
<main><aside>${[
    "Your profile",
    "Appearance",
    "Search engine",
    "Privacy & security",
    "Language",
    "Downloads",
    "Accessibility",
    "Reset preferences",
  ]
    .map((t) => "<div>" + t + "</div>")
    .join(
      "",
    )}</aside><article><small>Privacy & security　 /　 Site permissions</small><h1>Camera & microphone</h1>Choose how sites can use your devices.<figure>${row(
    "<b>Let sites ask for camera access</b>",
    "<i class=active></i>",
  )}${row("<b>Let sites ask for microphone access</b>", "<i></i>")}${row(
    "Default camera",
    "<button>Built-in HD　⌄</button>",
  )}</figure><h3>Custom permissions</h3><figure>${row(
    "meet.example.org",
    "Camera　<button>Allow　⌄</button>",
  )}${row(
    "stream.example.org",
    "Camera　<button>Block　⌄</button>",
  )}</figure></article></main>`,
);
add(
  "ko",
  1180,
  750,
  `
body{color:white;background:radial-gradient(ellipse at 90% 90%,#274650,#162334);text-align:center;--accent:#b6ebdf;--on:#162334}nav{border:0}main{max-width:358px;margin:37px auto}section{background:#fff1;padding:6px 32px 6px 6px;border-radius:45px;justify-content:space-between;gap:0}button{border-radius:28px;padding:10px 23px}figure{margin:34px auto;height:318px;width:318px;border-radius:50%;background:conic-gradient(#a9e6d8 68%,#ffffff13 0);padding:9px}div{border-radius:50%;height:100%;background:#1d303f;padding-top:71px;color:#c1dbde}h1{font-size:81px;letter-spacing:-4px;color:white}footer{opacity:.8;margin-top:42px}
`,
  `<nav><h2>◎　한동안</h2><span></span>기록　　 소리　　 환경설정</nav><main><section><button class=on>집중</button>짧은 휴식　긴 휴식</section><figure><div>남은 시간<h1>17:03</h1>2 / 4 세트</div></figure><button>↻　다시 시작</button>　<button class=on>Ⅱ　일시 정지</button><footer>Space 키로 멈추거나 이어서 시작하세요.</footer></main>`,
);
add(
  "en",
  1340,
  780,
  `
body{--accent:#0c5c9c}nav{background:#143f68;color:white}main{display:grid;grid-template-columns:198px 362px 1fr;height:706px}aside{padding:24px 17px;line-height:3;background:#eef5fd}button{font-size:15px}header{border-right:1px solid #ddd}header div{border-bottom:1px solid #ddd;padding:14px 19px}header div:nth-child(3){background:#dcf0ff;border-left:4px solid #1174bc}article{padding:40px}h1{margin-bottom:24px;font-size:31px}p{margin:19px 0;line-height:1.6}figure{margin:28px 0;border:1px solid #ddd;border-radius:8px;width:274px;padding:17px}
`,
  `<nav><h2>✉　North Mail</h2><button>⌕　Search messages　　　　　　　　　　　　　　</button><span></span>Alex Gray　⌄</nav><main><aside><button class=on>＋ New message</button><br><b>Inbox　　　 18</b><br>Starred<br>Sent<br>Drafts　　　2<br>Archive<br>Trash</aside><header><div>Inbox　　　　　Newest first ⌄</div>
${[
  "Liv Rivers",
  "Mira Chen",
  "Bill Dean",
  "Ava Ross",
  "Tess Carver",
  "Dev Patel",
  "Editorial",
]
  .map(
    (v, i) =>
      `<div>${row("<b>" + v + "</b>", "<small>" + (11 - i) + ":15</small>")}${
        [
          "Re: Contract",
          "Print proofs for tomorrow",
          "Lunch?",
          "Team updates",
          "New arrivals",
          "Project kickoff",
          "July issue",
        ][i]
      }</div>`,
  )
  .join("")}
</header><article><h1>Print proofs for tomorrow</h1>${row(
    "<b>Mira Chen</b> <small>to me　⌄</small>",
    "<small>Today at 10:15 AM</small>",
  )}<hr><p>Hi Alex,</p><p>We've just received our first set of print proofs for the summer issue. Could you check the full-page spreads on pages 7 and 13 before tomorrow?</p><p>The printer is holding the last slot on Friday for us.</p><p>Thanks,<br>Mira</p><figure>▧　Summer_proofs.pdf　 ↓<br><small>　　 2.4 MB</small></figure><button>↶　Reply</button>　<button>Forward　→</button></article></main>`,
);
add(
  "ko",
  1190,
  810,
  `
body{--accent:#86533d;color:#3e3832;background:#fffefa}nav h2{color:#864732}main{width:1000px;margin:38px auto}section{margin:20px 0}h1{font-size:31px}section.tab{border-bottom:1px solid #ded6cd;padding:10px 0 16px}b{color:#77412e}table{border-collapse:collapse;width:100%;text-align:left}td,th{padding:11px 14px;border-bottom:1px solid #ebe8e0}th{background:#f3efe6;font-size:15px}i{display:inline-block;width:29px;height:40px;border-radius:2px;vertical-align:middle;margin-right:16px;border-left:4px solid #0002;box-shadow:1px 1px 3px #8886}td:first-child{font-size:22px;color:#915731}tr:nth-child(2),tr:nth-child(4){background:#fff9ef}`,
  `
<nav><h2>북촌도서관</h2>자료 검색　 희망 도서　 이용 안내　 문화 행사<span></span>나의 도서관　　 로그아웃</nav><main>
<small>나의 도서관　›　도서 이용 내역</small><section class=tab><h1>대출 중인 책　<b>6</b></h1>예약 도서　2　　지난 대출 기록</section>
${row(
  "2권 선택됨 <button class=on>선택한 도서 연장</button>",
  "<button>반납 예정일순　⌄</button>",
)}
<table><tr><th>⊟</th><th>도서명</th><th>지은이</th><th>반납 예정일</th><th>연장 가능 여부</th></tr>
${[
  "달의 왼쪽",
  "우연히 만난 나무",
  "잉크 이야기",
  "작은 빵집",
  "풍경 수집가",
  "긴 겨울의 식탁",
]
  .map(
    (t, i) =>
      `<tr><td>${
        i === 0 || i === 2 ? "☑" : "□"
      }</td><td><i style="background:linear-gradient(150deg,hsl(${
        i * 64
      } 26% 45%) 42%,#e3d6bf 43%)"></i>${t}</td><td>${
        ["임희진", "고은솔", "김현우", "이선이", "지윤", "장성하"][i]
      }</td><td>2026.09.${10 + i * 2}</td><td>${
        i === 1 ? "예약 있음" : "<b>연장 가능</b>"
      }</td></tr>`,
  )
  .join(
    "",
  )}</table><section><small>예약자가 없는 도서에 한해 1회, 7일간 연장할 수 있습니다.</small></section></main>`,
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
