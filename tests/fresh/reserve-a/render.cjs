// From the project root, run node tests/fresh/reserve-a/render.cjs with Playwright + Chromium.
// All text, charts and illustrations are synthetic. No remote assets.
const {chromium} = require("playwright");
const path = require("node:path");
const cases = require("./cases.json");
const css = `
*{box-sizing:border-box}
body{padding:0 22px;margin:0;background:#fff;color:#222427;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;letter-spacing:-.3px}
nav,header,.row,.line{display:flex;align-items:center;justify-content:space-between}
nav{height:44px;padding:0 3px;font-weight:700;font-size:14px}
header{height:56px;font-size:17px;font-weight:700}
.line{padding:13px 0;border-bottom:1px solid #8185912c}
h1,h2,h3,p{margin:0}
h1{font-size:30px;letter-spacing:-1px;line-height:1.25}
h2{font-size:22px;line-height:1.3}
h3{font-size:18px}
small{font-size:13px;color:var(--sub,#777d83);line-height:1.5}
strong{color:var(--a)}
em{display:inline-block;font-size:12px;line-height:1.8;padding:1px 9px;font-weight:600;background:var(--chip);color:var(--a);border-radius:6px;font-style:normal}
.box{padding:18px;border-radius:19px;background:var(--card,white)}
button{font:inherit;border:none;font-weight:600;color:white;background:var(--a);border-radius:14px;padding:13px;display:block;width:100%}
footer{position:absolute;bottom:32px;left:22px;right:22px;text-align:center}
.space{height:20px}
.cursor{border-right:2px solid var(--a);padding-right:1px}
`;
const layout = (lang, style, html, width=390, height=844)=>({lang,style,html,width,height});
const top = (a,b,c)=>`<header><span>${a}</span><span>${b}</span><span>${c}</span></header>`;
const row = (a,b,cl='row')=>`<div class="${cl}"><div>${a}</div><div>${b}</div></div>`;
const line = (a,b)=>row(a,b,'line');
const gap = n=>`<div style="height:${n}px"></div>`;
const qr = Array.from({length:25*25},(_,i)=>{
 let x=i%25,y=Math.floor(i/25);
 for (const [cx,cy] of [[3,3],[21,3],[3,21]]) {
  let r=Math.max(Math.abs(cx-x),Math.abs(cy-y));
  if(r<=4)return r===3||r<=1?'<i></i>':'<i class="no"></i>';
 }
 return Math.sin(i*i*137+120)>0?'<i></i>':'<i class="no"></i>';
}).join('');
const secCss=`
body{--a:#156463;--chip:#ceede9;background:#f3f7f8;color:#0b373c}
.toggle{display:block;padding:3px;width:44px;border-radius:18px;background:#abb7b8}
.toggle:before{content:'';background:white;display:block;width:19px;height:19px;border-radius:100%}
.on{padding-left:22px;background:#188373}
.box{margin-top:10px;padding:5px 15px;border-radius:12px}
h3{font-size:15px;color:#62767b}
`;
const doc=`
body{color:#1f2637;--a:#2656c0;--chip:#deebff;--sub:#616980}
h1{font-size:27px}
p{font-size:17px;line-height:1.76;margin:15px 0}
`;
const msg=`<h1>여름휴가 중 도서실 운영 안내</h1>${gap(8)}<small>문화기획팀　 ·　박소영</small>
${gap(13)}<p>8월에는 도서실 운영 시간이 변경됩니다. 여름휴가 기간 중 방문하실 분들은 아래 시간을 참고해 주세요.</p>
<h3 style="margin-top:24px">8월 3일 – 8월 14일</h3>
<p>평일 오전 11시부터 오후 4시까지<br>점심시간에도 문을 엽니다.</p>`;
const pages=[
layout('ko',`
body{background:#191735;color:white;--a:#c5baff;--sub:#c5c2db}
.qr{display:grid;grid-template-columns:repeat(25,8px);width:240px;padding:20px;background:white;border-radius:22px;margin:0 auto}
.qr i{height:8px;background:#161532}.qr .no{background:white}
`,top('◩　PAGEWAVE','','도움말')+gap(38)+`
<center><h1>태블릿에서 로그인</h1>${gap(12)}<p>휴대폰 앱으로 아래 QR 코드를 스캔하세요.</p></center>
${gap(29)}<div class="qr">${qr}</div>${gap(18)}
<center><strong>남은 시간　01:47　　 ↻ 갱신</strong></center>
${gap(28)}<div class="box" style="background:#2c2a50">
<b>1　</b> 휴대폰에서 앱을 열어 주세요.${gap(15)}
<b>2　</b> 내 계정에서 QR 로그인을 누르세요.</div>
<footer><strong>이메일로 로그인　›</strong>${gap(17)}<small>다른 사람에게 QR 코드를 공유하지 마세요.</small></footer>`,470,820),
layout('ko',secCss,top('‹　계정','','')+gap(10)+`
<h1>로그인 및 보안</h1>${gap(19)}
<div class="box" style="padding:15px;background:#daeceb"><b>✓　계정을 안전하게 보호 중입니다</b>${gap(3)}<small>마지막 보안 점검　7월 13일 오후 5:28</small></div>
${gap(28)}<h3>로그인 방법</h3><div class="box">
${line('비밀번호','<strong>변경　›</strong>')}
${line('패스키','2개 등록　›')}
${line('인증 앱','<span class="toggle on"></span>')}
</div>
${gap(24)}<h3>추가 보호</h3><div class="box">
${line('새 기기 로그인 알림','<span class="toggle on"></span>')}
${line('생체 인증으로 잠금 해제','<span class="toggle"></span>')}
${line('로그인된 기기','3대　›')}
</div>
${gap(26)}<h3>복구</h3><div class="box">${line('복구 이메일','등록됨　›')}</div>`),
layout('ko',doc,top('‹　사내 소식','', '버전 2　 ···')+
`<div style="border-bottom:1px solid #dde1ef;padding:10px 0 13px"><strong>공지 내용</strong>　　 댓글 3　　 첨부 파일 1</div>
${gap(18)}<em>열람 권한만 있음</em>${gap(18)}${msg}
<p>무인 반납함은 건물 1층 로비에 있습니다. 도서실 운영 시간 외에는 반납함을 이용해 주세요.</p>
<footer>${line('♡　좋아요 12','공유 링크 복사')}<small>7월 20일 오후 1:05에 게시됨</small></footer>`,420,850),
layout('ko',doc+`
.bar{background:#f0f4fc;margin:11px -22px;padding:12px 22px;border-top:1px solid #dde1ed;border-bottom:1px solid #dde1ed}
`,top('취소','초안 저장됨','<strong>발송</strong>')+
line('받는 사람　<em>전 직원　×</em>','＋')+
`<div class="bar">문단　⌄　|　<b>B</b>　　 <i>I</i>　　 <u>U</u>　|　링크　　 ＋ 삽입</div>
${gap(19)}${msg}
<p><span class="cursor">무인 반납함은 건물 1층에 있습니</span></p>
<footer>${line('<small>방금 자동 저장됨</small>','<strong>미리 보기</strong>')}</footer>`,420,850),
layout('en',`
body{background:#f6f4ed;--a:#213a39;color:#223c37}
button{font-size:16px;border-radius:9px;padding:15px}
small{font-size:14px}
`,top('▤　QUARTER','','Support')+gap(90)+`
<h1 style="font:40px/1.14 Georgia">Welcome back.</h1>
${gap(14)}<p>Sign in to your workspace to open the next edition of the newsroom.</p>
${gap(35)}<div class="box" style="border:1px solid #dedcd2">
${row('<b>North Ferry Press</b>','<small>Change ▾</small>')}<small>northferry.example.test</small></div>
${gap(23)}<button>Sign in with company SSO　→</button>
${gap(12)}<button style="background:transparent;border:1px solid var(--a);color:var(--a)">Use a passkey</button>
${gap(29)}<center><small>Trouble signing in?　<b>Get help</b></small></center>
<footer><small>Terms of service　　 Privacy policy</small></footer>`),
layout('en',secCss+`
body{--a:#ecdca1;background:#222629;--card:#32373a;color:#f3f3f4;--sub:#afb9bf}
h3{color:#c5cdd1}.on{background:#179582}
`,top('‹　Profile','','')+gap(10)+`
<h1>Privacy controls</h1>${gap(12)}
<p>Manage who can see your profile and contact you.</p>
${gap(30)}<h3>Audience</h3><div class="box">
${line('Posts','Friends　›')}${line('Friend list','Only me　›')}${line('Message requests','Everyone　›')}</div>
${gap(25)}<h3>Discoverability</h3><div class="box">
${line('Find me by phone number','<span class="toggle"></span>')}
${line('Show in search results','<span class="toggle on"></span>')}
${line('Suggest me to contacts','<span class="toggle"></span>')}
</div>
${gap(16)}<small>You can still send people a direct link even if search visibility is off.</small>
${gap(18)}<div class="box">${line('Blocked accounts','7　›')}</div>`)
];
(async()=>{
 if (cases.length!==pages.length) throw Error("Missing case");
 const browser=await chromium.launch();
 try{
 for(const [index,{width,height,html,style,lang}] of pages.entries()){
 const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:2,locale:lang,offline:true});
 await page.setContent(`<!doctype html><html lang="${lang}"><meta charset="utf-8"><style>${css+style}</style><body><nav><span>9:41</span><span>▴▴　5G　▰</span></nav>${html}</body></html>`);
 await page.evaluate(()=>document.fonts.ready);
 const over=await page.evaluate(()=>[document.documentElement.scrollWidth-innerWidth,document.documentElement.scrollHeight-innerHeight]);
 const id=cases[index].id;
 if(over.some(Boolean))console.warn("overflow",id,over);
 await page.screenshot({path:path.join(__dirname,id+'.png')});
 await page.close();
 }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
