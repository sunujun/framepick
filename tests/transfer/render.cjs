// Run from project root. Playwright needs a local Chromium installation.
// node tests/transfer/render.cjs
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const out = path.resolve(__dirname, '../../artifacts/transfer');
const styles = `
*{box-sizing:border-box}body{margin:0;color:#192330;background:white;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif}
button,input{color:inherit;font:inherit;padding:9px 15px;border:1px solid #d8dfe8;background:white;border-radius:8px}
button{font-weight:550}h1,h2,h3,p{margin:0}h1{font-size:32px;letter-spacing:-.9px;line-height:1.25}
h2{font-size:22px}h3{font-size:17px}small{font-size:13px;color:#748296}.row,.split{display:flex;align-items:center;gap:14px}
.split{justify-content:space-between}.rule{height:1px;background:#e3e7e9}nav{padding:16px 4%;display:flex;gap:36px;align-items:center;border-bottom:1px solid #e1e4e8}
.logo{font-weight:820;font-size:23px;letter-spacing:-.8px}.end{margin-left:auto}.pill{padding:4px 11px;color:#06775c;background:#e0f7eb;border-radius:30px;font-size:13px}
.primary{color:white;background:var(--accent,#214ac6);border:none}.card{padding:22px;border-radius:14px;background:white;border:1px solid #e5e8ef}
`;
const screens = {};
screens['01'] = [1280,800,'ko',`
body{background:#f1ece1;color:#292418;--accent:#1c4937}nav{border-color:#938575}
header{padding:54px 9% 36px}h1{font-size:49px;margin:12px 0}.logo{font-family:Georgia,serif;font-size:31px}
.scene{height:360px;background:radial-gradient(ellipse at 70% 85%,#263e31 0 9%,transparent 10%),linear-gradient(149deg,transparent 51%,#49634e 51%),linear-gradient(203deg,transparent 44%,#87916c 44% 57%,transparent 57%),linear-gradient(160deg,transparent 52%,#657e61 52%),radial-gradient(circle at 22% 30%,#ece6c6 3%,transparent 3.2%),linear-gradient(#829999,#d6cfa8)}
aside{position:fixed;inset:0;background:#0e1817a6;display:grid;place-items:center}
section{position:relative;width:435px;padding:42px 38px 33px;background:white;box-shadow:0 12px 50px #12171b40;border-radius:16px}
h2{font-size:25px;margin:0 0 8px}label{display:block;margin-top:20px;font-size:14px;font-weight:600}
input,section button{width:100%;padding:13px;margin-top:7px;font-size:16px}section button{margin:23px 0 15px}
footer{text-align:center;margin-top:23px;padding-top:22px;border-top:1px solid #e9e9e9;font-size:14px}a{color:#275a45;font-weight:600}
`,`
<nav><b class="logo">Morrow.</b>읽을거리<span>여행 지도</span>작가들<span class="end">구독하기</span><button>내 서재</button></nav>
<header>산책 &nbsp; / &nbsp; 전라남도<h1>섬과 숲, 느리게 걷는 길</h1>조은재 &nbsp;·&nbsp; 2026년 5월 12일 &nbsp;·&nbsp; 8분</header>
<div class="scene"></div><p style="margin:30px 10%;font-size:20px">첫 배를 타려 새벽부터 나섰다. 작은 항구에 닿자 골목 너머에서 살짝 안개가 걷혔다.</p>
<aside><section><span style="position:absolute;right:23px;top:13px;font-size:24px">×</span>
<h2>다시 만나 반가워요</h2><small>내 서재를 열려면 계정을 확인해 주세요.</small>
<label>이메일 주소<input placeholder="name@example.com"></label>
<label>비밀번호<input type="password" value="placeholder"></label>
<button class="primary">계속하기</button><center><a>비밀번호를 잊으셨나요?</a></center>
<footer>처음 오셨나요? &nbsp; <a>회원가입</a></footer></section></aside>
`];
const slots = [
[[0,1.5,'Voice session','M. Chen'],[3,2.5,'String quartet','Nora Lewis'],[6,2,'Mix review','John Parker']],
[[1,2,'Film score','Theo Bell'],[5,1.5,'Piano takes','Nora Lewis']],
[[.5,2,'Percussion','Ana Torres'],[3.5,1,'Voice session','M. Chen'],[5,3,'Final mix','Theo Bell']],
[[2,1.5,'Audition','John Parker'],[4,2.5,'Guitar overdubs','C. Ward']],
[[0,1,'Sound check','John Parker'],[2.5,3,'Live session','J. Stone'],[6,1.5,'Playback','C. Ward']]
];
const time = n => String(9+Math.floor(n)).padStart(2,'0')+(n%1?':30':':00');
screens['02'] = [1350,900,'en',`
body{--accent:#6440ca}nav{padding:14px 3%}.logo{color:#5437ac}header{padding:23px 3%}
main{display:grid;grid-template-columns:83px repeat(5,1fr);margin-right:35px}
.day{height:72px;text-align:center;font-size:13px;letter-spacing:.8px;color:#69708a}.day b{font-size:24px;display:block;color:#28273e}
.today b{margin:auto;width:37px;border-radius:50%;color:white;background:#6942ce}
.col{height:584px;border-left:1px solid #dee0e9;position:relative;background:repeating-linear-gradient(#dee0e9 0 1px,white 1px 36px,#f2f1f5 36px 37px,white 37px 73px)}
article{position:absolute;left:4px;right:5px;border-radius:5px;padding:6px 10px;font-size:13px;line-height:1.4;border-left:4px solid}
article b{display:block;font-size:15px}.hours{font-size:12px;color:#747785;text-align:right;padding-right:13px;transform:translateY(-8px)}
`,`
<nav><span class="logo">◈ TakeTwo</span><b>Studio A ⌄</b> Clients <span>Equipment</span><button class="end primary">＋ New booking</button></nav>
<header class="split"><div class="row"><h2>June 8 – 12, 2026</h2><button>‹ &nbsp;&nbsp;&nbsp; ›</button><button>Today</button></div><div class="row"><small>London · GMT+1</small><button>Week &nbsp;⌄</button></div></header>
<main><div></div>${['Mon','Tue','Wed','Thu','Fri'].map((day,i)=>`<div class="day ${i===2?'today':''}">${day}<b>${8+i}</b></div>`).join('')}
<div class="hours">${Array.from({length:9},(_,i)=>`<div style="height:73px">${time(i)}</div>`).join('')}</div>
${slots.map((day,i)=>`<div class="col">${day.map(([start,len,name,person],j)=>{
 const [fg,bg]=[['#4f399a','#ede8ff'],['#20675f','#d4f4ef'],['#904d14','#ffebd7']][(i+j)%3];
 return `<article style="top:${start*73+2}px;height:${len*73-4}px;color:${fg};background:${bg}"><b>${name}</b>${time(start)} – ${time(start+len)}<br>${person}</article>`;
}).join('')}</div>`).join('')}</main>
`];
screens['03'] = [412,865,'ko',`
body{background:#f3f5f8}nav{background:white;justify-content:space-between;padding:15px 21px;font-size:19px}nav span{font-size:24px}
header{background:white;padding:22px 23px 25px}h1{font-size:29px;margin:12px 0 4px}h3{margin-bottom:16px}
.progress{margin:26px 0 10px;background:linear-gradient(90deg,#086cca 68%,#e2e6ec 68%);height:7px;border-radius:8px}
section{background:white;margin:10px 0;padding:20px 23px}.split{font-size:14px}article{display:grid;grid-template-columns:68px auto 1fr;gap:14px;height:62px;font-size:15px}
.dot{width:10px;height:10px;margin-top:6px;background:#cbd1dc;border-radius:50%;position:relative}
article:not(:last-child) .dot:after{content:'';position:absolute;left:4px;top:10px;width:2px;height:52px;background:#e7eaf0}
article:first-of-type .dot{background:#0765c6;box-shadow:0 0 0 4px #e1efff}article:first-of-type b{color:#0765c6}
`,`
<nav><span>‹</span><b>내 택배</b>•••</nav><header><div class="split">다온택배 &nbsp; 6042 8201 3318 <small>번호 복사</small></div>
<h1>오늘 도착해요</h1>오후 2시 ~ 4시 도착 예정<div class="progress"></div><div class="split"><small>상품 인수</small><small>이동 중</small><b style="color:#086cca">배송 출발</b><small>배송 완료</small></div></header>
<section><h3>배송 이력</h3>${[['09:23','배송 출발','연남 집배점 · 김하늘 기사님'],['07:10','지역 터미널 도착','서울 마포구'],['02:46','간선 상차','곤지암 허브'],['18:02','상품 인수','경기 양주시']].map(([t,label,loc],i)=>`<article><div>${t}<br><small>6월 ${i===3?8:9}일</small></div><div class="dot"></div><div><b>${label}</b><br><small>${loc}</small></div></article>`).join('')}</section>
<section><h3>받는 곳</h3><b>박*영</b> &nbsp; 010-••••-5269<p style="margin:8px 0">서울 마포구 성미산로 **길 **</p><small>문 앞에 놓아 주세요.</small></section>
<center><button style="width:90%;margin-top:5px">기사님께 연락하기</button></center>
`];
screens['04'] = [390,844,'en',`
body{background:#121519;color:#f3f4f7;--accent:#88e6d3;padding:16px 20px}small{color:#a1acbb;font-size:14px}
nav{padding:0;border:0;font-size:18px}h1{font-size:26px;margin:25px 0 0}h3{margin:25px 0 10px;color:#9ea9b5;font-size:13px;letter-spacing:1px}
section{background:#24282f;border-radius:16px;padding:0 16px}.split{min-height:60px;padding:13px 0;font-size:16px}
.split+.split{border-top:1px solid #373c44}i{width:43px;height:25px;background:#555c65;border-radius:24px;display:flex;padding:3px}
i:before{content:'';background:white;border-radius:50%;width:19px}i.on{justify-content:flex-end;background:#4abfa9}b{color:var(--accent)}
button{background:#353b43;border:none;padding:6px 12px}.primary{color:#173832}footer{display:flex;gap:5px;margin-top:7px}footer button{flex:1;padding:10px 0}
`,`
<nav>‹ &nbsp; Devices <b class="end">Done</b></nav><h1>Front door camera</h1><small>Connected · Battery 86%</small>
<h3>DETECTION</h3><section><div class="split">Motion alerts<i class="on"></i></div><div class="split"><div>People only<br><small>Ignore pets and vehicles</small></div><i class="on"></i></div><div class="split">Sensitivity <b>Medium &nbsp;›</b></div></section>
<h3>RECORDING</h3><section><div class="split">Include audio<i></i></div><div class="split" style="display:block">Clip length<footer><button>10 sec</button><button class="primary">30 sec</button><button>60 sec</button></footer></div></section>
<h3>AT NIGHT</h3><section><div class="split">Night vision <b>Auto &nbsp;›</b></div><div class="split">Turn on spotlight<i></i></div></section>
`];
screens['05'] = [1180,760,'ko',`
body{background:#f6f5f2;--accent:#e75a32}nav{background:white;padding:14px 29px}.logo{color:#e75a32}
header{display:flex;justify-content:center;gap:23px;background:#fff;padding:13px;border-bottom:1px solid #ddd;font-size:17px}
article{margin:26px auto;width:808px;background:white;padding:55px 66px;box-shadow:0 2px 10px #34240010;min-height:575px}
h1{font-size:36px;margin:10px 0 28px}p{font-size:18px;line-height:1.9;margin:12px 0 26px}em{background:#fff1b7;font-style:normal}
`,`
<nav><span class="logo">pulp</span> / &nbsp; 한낮의 편지 &nbsp; / &nbsp; 6월호 초안 <small class="end">✓ 방금 저장됨</small><button>미리 보기</button><button class="primary">발행하기</button></nav>
<header>↶ &nbsp; ↷ &nbsp; │ &nbsp; 본문 &nbsp;⌄ &nbsp; │<b>B</b><i>I</i><u>U</u><s>S</s> A⌄ &nbsp; │ &nbsp; ≡ &nbsp; •≡ &nbsp; 1≡ &nbsp; ❝ &nbsp; │ &nbsp; ＋ 삽입</header>
<article><small>제목</small><h1>무대 뒤에서 만난 여름</h1><div class="rule"></div>
<p>안녕하세요, 한낮의 편지를 쓰는 수현입니다.<br>지난 토요일에는 오래된 인쇄소를 고쳐 만든 작은 공연장에 다녀왔어요. 첫 곡이 시작되자 천장에 매달려 있던 종이 조각들이 가볍게 흔들렸습니다.</p>
<h2>이번 주에 함께 듣고 싶은 곡</h2>
<p>첫 번째 곡은 유리 정원의 <em>‘오후 네 시’</em>예요. 기타 소리가 잦아들 무렵 창밖에서 들려오는 새소리에 귀를 기울여 보세요.</p>
<p>두 번째로 고른 곡은<span style="border-right:2px solid #e75a32"></span></p>
</article>`];
const bills = [['반달문구','245,000'],['소나무기획','3,142,000'],['여백 인쇄소','85,400'],['온종일 커피','912,000'],['임지성 건축','1,200,000'],['둥근책방','168,500'],['한빛교육','432,000'],['파랑 스튜디오','2,190,000']];
screens['06'] = [1130,808,'ko',`
body{--accent:#1537a0}nav{padding:15px 5%;background:#102750;color:#fff}.logo{margin-right:20px}main{margin:34px 5%}
header{margin:22px 0 15px}input{width:280px}table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}
th{color:#677386;background:#f6f7fb}td,th{padding:14px 12px;border-bottom:1px solid #e6e9f0}td:first-child{color:#2349c2;font-size:17px}
td:nth-child(4),th:nth-child(4){text-align:right;padding-right:45px}footer{margin-top:18px}tr.selected{background:#f0f6ff}
`,`
<nav><b class="logo">세모장부</b>매출 관리 <span>거래처</span>정산<span class="end">다락 디자인 ⌄</span></nav>
<main><div class="split"><h1>청구서 <small>총 46건</small></h1><button class="primary">＋ 새 청구서</button></div>
<header class="row"><input placeholder="거래처 또는 청구 번호 검색"> <button>2026년 6월 ⌄</button><button>모든 상태 ⌄</button><b class="end">2건 선택</b><button>일괄 발송</button></header>
<table><thead><tr><th>⊟</th><th>청구 번호</th><th>거래처</th><th>금액 (원)</th><th>납부 기한 ↓</th><th>상태</th><th></th></tr></thead><tbody>
${bills.map(([client,sum],i)=>`<tr class="${i===1||i===5?'selected':''}"><td>${i===1||i===5?'☑':'□'}</td><td>INV-26-${192-i}</td><td><b>${client}</b></td><td>${sum}</td><td>2026.06.${30-i*2}</td><td>${i%2?'<span class="pill" style="background:#fff1d8;color:#aa5807">미수</span>':'<span class="pill">입금 완료</span>'}</td><td>•••</td></tr>`).join('')}
</tbody></table><footer class="split"><small>46건 중 1–8</small>‹ &nbsp; ① &nbsp; 2 &nbsp; 3 &nbsp; 4 &nbsp; 5 &nbsp; 6 &nbsp; ›</footer></main>`];
screens['07'] = [1390,800,'en',`
body{background:#101d25;color:white;font-variant-numeric:tabular-nums}nav{border-color:#33404b;color:#c5d4d8}.logo,strong{color:#6ce4cd}
main{padding:30px 4%}button,.card{background:#192c36;border-color:#374651}small{color:#aec5cf}section{display:grid;gap:19px;grid-template-columns:repeat(4,1fr);margin:24px 0}
h1{font-weight:590}h2{font-size:35px;margin:5px 0}article{display:grid;grid-template-columns:1.9fr 1fr;gap:19px}.bar{margin-top:7px;background:#2a424e;border-radius:4px;height:12px}
.bar div{background:#62ddc7;height:100%;border-radius:4px}label{display:flex;justify-content:space-between;margin-top:27px}
`,`
<nav><b class="logo">⟠ Voltbank</b> Network <span>Sites</span> Maintenance <span class="end">● &nbsp; Live &nbsp; · &nbsp; 14:30 UTC</span></nav>
<main><header class="split"><h1>Fleet performance</h1><div class="row"><button>All sites &nbsp;⌄</button><button>Today &nbsp;⌄</button></div></header>
<section>${[['Current output','38.6 MW','↑ 4.1%'],['Energy generated','218 MWh','↑ 8.3%'],['Availability','98.7%','↑ 0.6 pp'],['Sites online','17 / 18','1 under maintenance']].map(([a,b,c],i)=>`<div class="card">${a}<h2>${b}</h2><strong style="color:${i===3?'#f6c280':'#6ce4cd'}">${c}</strong> ${i<3?'<small>vs yesterday</small>':''}</div>`).join('')}</section>
<article><div class="card"><div class="split"><h3>Power output · MW</h3><small><strong>━ Today</strong> &nbsp;&nbsp; ┄ Forecast</small></div>
<svg viewBox="0 0 740 310" style="margin-top:18px;width:100%"><defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#50dbc8" stop-opacity=".45"/><stop offset="100%" stop-color="#50dbc8" stop-opacity=".01"/></linearGradient></defs>
${[0,1,2,3,4,5].map(i=>`<path d="M40 ${25+i*48}h680" stroke="#35505d"/><text x="6" y="${30+i*48}" fill="#a4bdc9">${50-i*10}</text><text x="${24+132*i}" y="294" fill="#a4bdc9">${String(5+2*i).padStart(2,'0')}:00</text>`).join('')}
<path d="M40 265 Q180 261 307 136 T539 49 T720 98" stroke="#b5c4ce" fill="none" stroke-width="2" stroke-dasharray="5 6"/>
<path d="M40 265L75 262 114 248 150 237 190 211 215 214 268 158 328 129 362 81 397 88 443 62 477 68 536 39 580 48 618 74 668 80V265Z" fill="url(#fill)"/>
<path d="M40 265L75 262 114 248 150 237 190 211 215 214 268 158 328 129 362 81 397 88 443 62 477 68 536 39 580 48 618 74 668 80" stroke="#62ddc7" fill="none" stroke-width="3"/><circle cx="668" cy="80" r="5" fill="#62ddc7"/></svg></div>
<div class="card"><h3>Generation by region</h3>${[['Coastal',76],['Highlands',61],['East Valley',42],['Central',26],['North',13]].map(([region,n])=>`<label>${region}<b>${n} MWh</b></label><div class="bar"><div style="width:${n*1.22}%"></div></div>`).join('')}</div></article></main>`];
(async()=>{
  fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch();
  try {
    for(const [id,[width,height,lang,css,markup]] of Object.entries(screens)){
      const page=await browser.newPage({viewport:{width,height},locale:lang,offline:true});
      await page.setContent(`<!doctype html><html lang="${lang}"><meta charset="utf-8"><style>${styles}${css}</style><body>${markup}</body></html>`);
      await page.evaluate(()=>document.fonts.ready);
      const overflow=await page.evaluate(()=>[document.documentElement.scrollWidth-innerWidth,document.documentElement.scrollHeight-innerHeight]);
      if(overflow.some(Boolean)) console.warn(id,'overflow',overflow);
      await page.screenshot({path:path.join(out,id+'.png')});
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
