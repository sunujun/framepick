// From the project root, run node tests/fresh/final-b/render.cjs with Playwright + Chromium.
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
const tune = `
body{background:#151820;color:#fdfdf7;--a:#eab872;--sub:#a1a7b7;--card:#252834;--chip:#41352b}
.notes{border-bottom:1px solid #454755;padding:13px 0;display:flex;align-items:center;justify-content:space-between}
.note{display:inline-grid;place-items:center;width:44px;height:54px;border:1px solid #636675;border-radius:18px;color:#b8bfd1;font-weight:700;font-size:18px}
.on{background:#eab872;color:#151820;border:none}
`;
const notes = [['D2','73.42'],['A2','110.00'],['D3','146.83'],['G3','196.00'],['B3','246.94'],['E4','329.63']];
const tick = Array.from({length:41},(_,i)=>`
<g transform="rotate(${(i-20)*3} 170 193)">
<path stroke="${i===20?'#69d8c5':i%5?'#696f80':'#dddfeb'}" stroke-width="${i%5?1:2}" d="M170 31v${i%5?11:20}"/>
</g>`).join('');
const art = `
body{background:#f0eedf;color:#1b281e;--a:#233725;--chip:#e1e6d6;--sub:#61695c}
header{font:600 15px/1.3 -apple-system,sans-serif}
`;
const pages=[
layout('ko',tune,
top('〈　기타 튜너','','A4  440 Hz　⌄')+gap(25)+`
<center><strong>●　마이크 입력 중</strong>${gap(14)}
<svg viewBox="0 0 340 225" width="100%">
${tick}
<g fill="#eeeef6" font-size="14" text-anchor="middle">
<text x="25" y="139">−50</text><text x="170" y="20">0</text><text x="314" y="139">+50</text>
</g>
<path d="M166 191L133 60L174 191Z" fill="#eab872"/><circle cx="170" cy="193" r="14" fill="#eab872"/><circle cx="170" cy="193" r="7" fill="#151820"/>
</svg>
<div style="font:600 84px/1 Georgia;letter-spacing:-4px">D<sub style="font-size:44px">2</sub></div>
${gap(10)}<b style="font:19px ui-monospace,monospace">72.91 Hz</b>
${gap(22)}<h2><strong>−12 cents　↗</strong></h2>
${gap(6)}<p>6번 줄을 조금 더 조여 주세요.</p></center>
${gap(43)}${row('<b>Drop D　⌄</b>','<small>자동 감지 중</small>')}
${gap(12)}<div class="row">${notes.map(([note],i)=>`<div class="note ${i?'':'on'}">${note}</div>`).join('')}</div>
<footer><b>Ⅱ　측정 일시 정지</b></footer>`,390,844),
layout('ko',tune,top('〈　조율법','','♡')+gap(12)+`
<em>일렉트릭 기타　·　6현</em>${gap(12)}
<h1 style="font:56px/1 Georgia">Drop D</h1>${gap(14)}
<p style="color:#c0c5d3;line-height:1.65">표준 조율에서 가장 굵은 줄만 한 음 내립니다. 낮고 묵직한 리프를 연주하기에 좋습니다.</p>
${gap(22)}<div class="box" style="padding:17px 20px 10px">
${row('<small>줄 번호　　　 기준 음</small>', '<small>목표 주파수</small>')}
${notes.map(([note,hz],i)=>row(`<small>${6-i}번 줄</small>　　　 <b style="color:${i?'white':'#eab872'}">${note}</b>`,`<span style="font:15px ui-monospace,monospace">${hz} Hz</span>`,'notes')).join('')}
</div>${gap(15)}<small>기준 피치　A4 = 440 Hz</small>
<footer><button style="color:#151820">이 조율법으로 튜너 열기　→</button></footer>`),
layout('en',art+`
body{background:#241c31;color:#f7f3e6;--a:#ebfe93}
button{border-radius:40px;color:#241c31}
`,top('◇　PLINTH　/　Audio','','EN　⌄')+
`<svg viewBox="0 0 340 300" style="width:100%;display:block;margin:16px 0">
<defs><linearGradient id="grad" x2="0" y2="100%"><stop stop-color="#d5c1fc"/><stop offset="1" stop-color="#7356aa"/></linearGradient></defs>
<rect width="340" height="300" rx="6" fill="#30253f"/>
<path d="M53 235V117a73 73 0 0 1 146 0v118Z" fill="url(#grad)"/>
<path d="M135 265V152a70 70 0 0 1 140 0v113Z" fill="#f0a580"/>
<path d="M135 235V152a70 70 0 0 1 64-70v153Z" fill="#dc6e79"/>
<ellipse cx="170" cy="147" rx="158" ry="44" stroke="#efff9f" stroke-width="2.5" fill="none" transform="rotate(-24 170 147)"/>
<circle cx="279" cy="74" r="16" fill="#efff9f"/>
</svg>
<strong style="letter-spacing:2px;font-size:12px">INDEPENDENT ART TOURS</strong>${gap(12)}
<h1 style="font:45px/.99 Georgia;letter-spacing:-1.7px">Let the gallery<br>speak to you.</h1>
${gap(14)}<p style="color:#d2c6e1">Hear the artists behind the work. Follow a curator or explore on your own, right here in your browser.</p>
<footer><button>Start your free audio tour　→</button>${gap(13)}<small style="color:#c9bfd4">Headphones recommended　·　No app required</small></footer>`,393,852),
layout('en',art+`
.field{background:#fdfdf7;padding:11px 13px;border-radius:9px;margin:6px 0 16px;border:1px solid #cacbbf}
label{font-size:14px;font-weight:600}
`,top('Cancel','Artist bio','Save')+gap(12)+`
<div class="row" style="justify-content:flex-start;gap:17px">
<div style="height:73px;width:73px;border-radius:50%;background:conic-gradient(from 50deg,#c55831 0 25%,#354f36 25% 75%,#e4b755 75%)"></div>
<div><b>Replace portrait　↗</b><br><small>Square, at least 400 px</small></div></div>
${gap(24)}<label>Display name</label><div class="field">Ari Green</div>
<label>Based in</label><div class="field">Reading, UK</div>
<label>Medium</label>
<div class="field">${row('<em>Printmaking　×</em>　<em>Drawing　×</em>','＋')}</div>
${row('<label>Short biography</label>','<small>For the printed catalogue</small>')}
<div class="field" style="height:170px;border:2px solid #46734e">Ari works with found materials and wooden printing blocks. Their latest series explores <span class="cursor">the waterways of</span></div>
<small>Keep your bio under 300 characters.</small>
<footer><button>Save changes</button></footer>`,390,844)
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
