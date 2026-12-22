// From the project root, run node tests/fresh/mobile/render.cjs with Playwright + Chromium.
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
const food = 'body{--a:#bf4a19;--chip:#ffe8d5;background:#fffcf7;color:#392e23}';
const ingredients=[['스파게티','100 g'],['바질 잎','25 g'],['올리브오일','3 큰술'],['구운 잣','1 큰술']];
const pages=[
layout('ko', food+`
ol{padding-left:20px;margin:10px 0} li{margin:8px 0}li::marker{color:var(--a);font-weight:700}
`,
top('‹ 내 요리책','', '수정　 ···')+gap(12)+`
<em>파스타</em>${gap(10)}<h1>바질 페스토 파스타</h1>
${gap(12)}<small>지윤의 부엌　 ·　2026. 06. 09</small>
${gap(20)}<div class="box" style="background:#f7edde;text-align:center">
${top('1인분','조리 20분','난이도 하')}</div>
${gap(24)}<h3>필요한 재료</h3>
${ingredients.map(([a,b])=>line(a,'<b>'+b+'</b>')).join('')}
${gap(24)}<h3>만드는 법</h3>
<ol><li>소금을 넣은 끓는 물에 면을 8분 삶아요.</li><li>바질과 잣에 올리브오일을 넣고 갈아 주세요.</li><li>삶은 면에 페스토와 면수를 넣고 버무려요.</li></ol>
<footer>${row('♡　8명','<strong>친구에게 공유하기　↗</strong>')}</footer>
`),
layout('ko',food+`
.field{border:1px solid #e6dacf;background:white;padding:13px;border-radius:10px;margin:6px 0 18px}
.grid{display:grid;grid-template-columns:1fr 104px 24px;gap:10px;align-items:center}
.grid .field{margin:0;padding:10px 12px}
`,
top('취소','내 레시피','<strong>저장</strong>')+gap(17)+`
<b>요리 이름</b><div class="field" style="border-color:var(--a)"><span class="cursor">바질 페스토 파스타</span></div>
${row('분량','<b>⊖　　2인분　　⊕</b>', 'line')}${line('조리 시간','30분　⌄')}
${gap(24)}${row('<b>재료</b>','<small>순서를 끌어서 바꿀 수 있어요</small>')}${gap(12)}
<div class="grid">${ingredients.map(([name],i)=>`<div class="field">${name}</div><div class="field">${['200 g','50 g','6 큰술','2 큰술'][i]}</div><strong>⊖</strong>`).join('')}</div>
${gap(12)}<strong>＋ 재료 추가</strong>${gap(22)}
<b>조리 과정</b><div class="field">소금을 넣은 끓는 물에 면을 8분 삶아요.</div>
<strong>＋ 단계 추가</strong>
`),
layout('en',`
body{--a:#5745cb;background:#f7f7fe;color:#222140}
.cells{display:flex;justify-content:space-between;margin:32px 0 12px}
.cells b{width:47px;background:white;font-size:27px;min-height:58px;border-radius:12px;border:1px solid #d5d4e5;display:grid;place-items:center}
.pad{position:absolute;bottom:0;left:0;right:0;background:#dadde5;padding:9px 7px 40px;display:grid;gap:7px;grid-template-columns:repeat(3,1fr)}
.pad div{border-radius:7px;text-align:center;background:white;font-size:23px;padding:6px;box-shadow:0 1px 1px #0003}
`,
top('‹ Back','','Help')+gap(26)+`
<strong>VAULT　 /　 SIGN IN</strong>${gap(15)}<h1>Check your email</h1>
${gap(12)}<p>Enter the six-digit code we sent to<br><b>nora@example.test</b> to finish signing in.</p>
<div class="cells"><b>6</b><b>2</b><b>9</b><b>0</b><b style="border:2px solid var(--a)"><span class="cursor"> </span></b><b></b></div>
<small>Send another code in 0:25</small>${gap(28)}<button>Verify &amp; sign in</button>
${gap(16)}<center><strong>Use a different email</strong></center>
<div class="pad">${[1,2,3,4,5,6,7,8,9,'',0,'⌫'].map(k=>`<div ${typeof k==='string'?'style="background:none;box-shadow:none"':''}>${k}</div>`).join('')}</div>
`,375,812),
layout('ko',`
body{--a:#1756ae;--chip:#e3f0ff;background:#eff3f8;color:#14213b}
.box{border-radius:13px;margin:10px 0;padding:14px}
`,
top('‹','서울역　→　부산역','⇄')+
row('<b>7월 17일 금요일　⌄</b>','어른 1명　⌄')+gap(14)+
line('<strong>출발 빠른 순　⌄</strong>','잔여석 있는 열차만　○')+
[['05:15','07:51','001','2시간 36분','59,800원'],['05:49','08:13','003','2시간 24분','매진'],['06:03','08:55','005','2시간 52분','53,500원'],['06:28','09:10','007','2시간 42분','59,800원'],['06:58','09:21','009','2시간 23분','매진']].map(([s,t,k,d,f])=>
`<div class="box">${row('<em>KTX '+k+'</em>','<small>'+d+'</small>')}${gap(8)}${row('<h2>'+s+' → '+t+'</h2>',f==='매진'?'<small>매진</small>':'<strong>'+f+'　›</strong>')}</div>`).join('')+
`<footer><small>일반실 기준 요금입니다</small></footer>`),
layout('en',`
body{--a:#196249;--chip:#d7eee4;background:#fafbf7;color:#24392f}
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:8px 4px;text-align:center}
.days div{height:42px;line-height:36px;border-radius:14px}
.dot:after{content:'';display:block;width:5px;height:5px;border-radius:50%;margin:-5px auto;background:#ef995d}
.box{border-left:4px solid var(--a);border-radius:7px;margin-top:13px;padding:12px 16px}
`,
top('Fieldwork','','Today　＋')+gap(18)+row('<h1>June 2026</h1>','<h2>‹　　›</h2>')+gap(24)+`
<div class="days">${['M','T','W','T','F','S','S'].map(k=>'<small>'+k+'</small>').join('')}
${Array.from({length:35},(_,i)=>`<div class="${[2,3,8,10,11,16,17,23,26,28].includes(i)?'dot':''}" style="${i===16?'background:var(--a);color:#fff':i>=30?'opacity:.35':''}">${i%30+1}</div>`).join('')}</div>${gap(24)}
${row('<h3>Wednesday, Jun 17</h3>','<em>2 events</em>')}
<div class="box" style="background:#e7f2e7"><b>Volunteer orientation</b><br><small>10:00 – 11:30 AM　·　Greenhouse</small></div>
<div class="box" style="background:#fbeee1;border-color:#e6964f"><b>Soil samples</b><br><small>2:00 – 4:00 PM　·　North field</small></div>
<footer>${row('<strong>Month</strong>','Week　　 Agenda')}</footer>`),
layout('ko',`
body{background:#161520;color:#fafafd;--a:#ff805d;--sub:#b1adba}
.wave{height:164px;display:flex;align-items:center;justify-content:space-evenly;background:linear-gradient(transparent 49%,#504556 50%,transparent 51%)}
.wave i{width:3px;background:var(--a);border-radius:4px}
.round{border-radius:50%;display:grid;place-items:center;background:#302c3a;height:66px;width:66px;font-size:22px}
`,
top('⌄','녹음기','···')+gap(44)+`
<center><strong>●　녹음 중</strong>${gap(15)}<div style="font:54px ui-monospace,monospace">04:32.8</div>${gap(8)}<small>스테레오　 ·　48 kHz</small></center>
${gap(50)}<div class="wave">${Array.from({length:80},(_,i)=>`<i style="height:${9+135*Math.abs(Math.cos(i/6)*Math.sin(i*0.824))}px"></i>`).join('')}</div>
${row('<small>04:30</small>','<small>04:32</small>')}${gap(38)}
<center>내장 마이크　⌄</center>
${gap(44)}<div class="row" style="padding:0 25px"><div class="round">⚑</div><div class="round" style="background:var(--a);color:#161520;height:88px;width:88px;font-size:38px">Ⅱ</div><div class="round">■</div></div>
${gap(14)}<div class="row" style="padding:0 44px"><small>마커</small><small>일시 정지</small><small>종료</small></div>`),
layout('ko',`
body{background:#322757;color:white;--a:#8050bc}
.box{color:#281d49;background:#faf7fe;border-radius:2px 2px 18px 18px}
small{font-size:14px}
`,top('‹','모바일 티켓','···')+gap(18)+`
<div style="border-radius:18px 18px 0 0;padding:22px 18px;background:radial-gradient(ellipse 82px 92px at 95% 3%,#fdd786 87%,transparent 88%),linear-gradient(120deg,#8963eb,#e67aa6)">
<b>CHAMBER　 /　 VOL. 6</b>${gap(20)}<h1>한여름의 현악 사중주</h1></div>
<div class="box">${line('<small>공연 일시</small>','<b>8월 28일 금요일　19:30</b>')}
${line('<small>공연장</small>','해솔아트홀 대극장')}
${line('<small>좌석</small>','<h3>1층 B구역 12열 03번</h3>')}
${line('<small>예매 번호</small>','R6G4Y09')}
${gap(20)}<div style="border-top:2px dashed #baa9d6;padding:30px 21px 10px">
<div style="display:flex;justify-content:center;height:85px">${Array.from({length:68},(_,i)=>`<div style="background:black;width:${(i*i+7*i)%5+1}px;margin-right:${1+i%2}px"></div>`).join('')}</div>
${gap(14)}<center><small>입장 시 바코드를 보여 주세요</small></center></div></div>
<footer>화면 밝기 최대로　☼</footer>`),
layout('en',`
body{background:#0f1d2a;color:white;--sub:#a1b8c9;--a:#64dbbe;--card:#1d3143}
.bars{display:flex;align-items:flex-end;justify-content:space-between;height:166px}
.bars div{width:25px;background:#60b9ee;border-radius:6px 6px 0 0;text-align:center;font-size:12px;color:white;padding-top:3px}
`,
top('Studio 9　⌄','','This week ◢')+gap(10)+'<h1>Team overview</h1>'+gap(22)+
row('<div class="box"><small>Tasks closed</small><h1>126</h1><strong>↗ 12% weekly</strong></div>','<div class="box"><small>Hours logged</small><h1>319</h1><strong>↗ 8% weekly　</strong></div>')+gap(15)+`
<div class="box">${row('<h3>Tasks closed</h3>','<small>Jun 1 – 7</small>')}
<div class="bars">${[20,13,24,31,17,9,12].map(v=>`<div style="height:${v*4.5}px;background:${v>30?'#49b097':'#437ea6'}">${v}</div>`).join('')}</div>
${gap(8)}${'<div class="row">'+['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(s=>'<small>'+s+'</small>').join('')+'</div>'}</div>
${gap(15)}<div class="box"><h3>Hours by project</h3>${gap(14)}
<div style="height:9px;border-radius:8px;background:linear-gradient(90deg,#64dbbe 55%,#5fb4f2 55% 82%,#c0abef 82%)"></div>
${gap(12)}${[['●　Studio site','55%'],['●　Seasonal campaign','27%'],['●　Strategy','18%']].map(([k,v],i)=>row('<span style="color:'+['#64dbbe','#5fb4f2','#c0abef'][i]+'">'+k+'</span>',v)).join('')}</div>`,412,870),
layout('ko',`
body{background:#f1f1dc;color:#173c31;--a:#28634b}
button{border-radius:32px}
`,top('✽　초록일기','','메뉴　≡')+
`<center>${gap(35)}<h1 style="font-size:37px">반려 식물과<br>더 오래, 더 건강하게</h1>
${gap(16)}<p>우리 집 환경에 맞는 물 주기 알림부터<br>잎사귀 사진으로 남기는 성장 기록까지.</p>
<svg viewBox="0 0 325 310" style="width:300px;margin-top:10px">
<circle cx="165" cy="159" r="129" fill="#e5ddb9"/>
<path d="M160 235 Q180 123 145 72 M163 195 Q155 133 71 110 M166 143 Q192 79 240 74 M164 209 Q196 153 270 145" stroke="#29583a" stroke-width="5" fill="none"/>
<path fill="#65855a" d="M163 196Q48 207 43 96Q135 93 163 196 M169 142Q165 25 265 64Q236 133 169 142"/>
<path fill="#245942" d="M160 116Q79 119 109 9Q194 26 160 116M165 206Q205 114 296 132Q265 230 165 206"/>
<path fill="#c86545" d="M111 213H219L204 292H126Z"/><path stroke="#f59566" stroke-width="16" d="M104 213H226"/>
</svg></center>
<footer><button>무료로 시작하기　→</button>${gap(16)}이미 회원이신가요?　<strong>로그인</strong></footer>`),
layout('en',`
body{background:#f0f0f6;--a:#087958}
.switch{display:block;width:44px;height:26px;border-radius:16px;padding:3px;background:#c7c8cc}
.switch:after{display:block;content:'';width:20px;height:20px;background:white;border-radius:50%}
.on{background:#20b87c;padding-left:21px}
.box{padding:4px 16px;margin:6px -3px 9px}
`,top('‹ Account','Playback','　　')+gap(24)+`
<small>AUDIO</small><div class="box">
${line('Normalize volume','<span class="switch on"></span>')}
${line('Crossfade','<span class="switch"></span>')}
${line('Streaming quality','<small>High　›</small>')}</div>
<small>Keep volume consistent between tracks.</small>${gap(30)}
<small>DOWNLOADS</small><div class="box">
${line('Wi-Fi only','<span class="switch on"></span>')}
${line('Audio quality','<small>Lossless　›</small>')}
${line('Remove played tracks','<span class="switch"></span>')}</div>
${gap(21)}<small>DEVICES</small><div class="box">
${line('Auto-connect in car','<span class="switch on"></span>')}
${line('Default speaker','<small>Living room　›</small>')}</div>
<small>Changes apply to all future playback.</small>`),
layout('ko',`
body{--a:#2355bb;--chip:#e4edff}
em{font-size:15px;font-weight:400}
.keyboard{position:absolute;bottom:0;left:0;right:0;background:#d3d7de;padding:9px 3px 33px}
.keys{display:flex;justify-content:center;gap:5px;margin:7px 0}
.keys div{background:white;border-radius:5px;box-shadow:0 1px #989ba0;width:33px;height:42px;text-align:center;line-height:42px;font-size:19px}
`,
top('닫기','새 메일','<strong>보내기</strong>')+
line('받는 사람　<em>alex@example.test　×</em>','＋')+line('참조　<small>추가</small>','⌄')+line('제목　　촬영 일정 공유','')+gap(19)+`
<p>안녕하세요.<br><br>화요일 오후에 스튜디오에서 뵙겠습니다.<br><span class="cursor">촬영에 필요한 자료는</span></p>
<div class="keyboard"><div style="margin:0 -3px 11px;padding:8px 20px;background:#e9edf2"><b>가</b>　　＋　　↶　　↷　　　　　　⌄</div>
${['ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ','ㅁㄴㅇㄹㅎㅗㅓㅏㅣ','⇧ㅋㅌㅊㅍㅠㅜㅡ⌫'].map(r=>`<div class="keys">${[...r].map(k=>'<div>'+k+'</div>').join('')}</div>`).join('')}
<div class="keys"><div style="width:65px">123</div><div>◎</div><div style="width:162px">간격</div><div style="width:88px">return</div></div></div>`),
layout('en',`
body{color:#332f29;background:#f8f5ed;--a:#774229}
.books{display:grid;grid-template-columns:1fr 1fr;gap:25px 24px}
.cover{padding:16px;margin-bottom:10px;height:163px;box-shadow:1px 5px 10px #352c1821,inset 6px 0 0 #0002;font:24px/1.06 Georgia,serif;color:white}
h1{font:38px Georgia,serif}
`,top('Shelf','','Search　　 ＋')+gap(8)+'<h1>My books</h1>'+
line('<strong>Reading (4)</strong>　　 Saved　　 Finished','')+gap(14)+
row('<small>Recently opened　⌄</small>','☷　⊞')+gap(19)+`
<div class="books">${[['June Ice','L. Hudson','#5a8498',37],['Low Tide','Nina Pi','#d56a4c',64],['A Fine Line','Ara Day','#514569',12],['Out There','S. Hart','#38655c',90]].map(([name,author,color,p])=>`<div><div class="cover" style="background:radial-gradient(ellipse at 88% 108%, #f9d876 0% 24%,transparent 24.5% 33%,#fffa 33% 35%,transparent 35.5%),${color}">${name}${gap(7)}<span style="font:12px -apple-system">${author}</span></div>${row('<b>'+name+'</b>','<small>'+p+'%</small>')}${gap(7)}<div style="background:linear-gradient(90deg,${color} ${p}%,#dedbd0 ${p}%);height:4px"></div></div>`).join('')}</div><footer>${row('Explore','<strong>My books</strong>　　　Profile')}</footer>`)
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
