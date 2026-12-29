// One browser trace per case. Playwright and Qwen see the very same interaction.
// Only the independent oracle can see which build serves a particular page.
import { chromium, webkit } from "playwright";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { createGuard, validateTarget } from "./guard.mjs";
import { choices } from "./qa-discover.mjs";

const delta = start => Math.round((performance.now() - start) * 100) / 100;
const options = {
  appPort: Number(process.env.FRAMEPICK_PORT || 4699),
  trackingPort: Number(process.env.FRAMEPICK_TRACKING_PORT || 4807),
  localOnly: true, allowLocal: true,
};
export const target = value => validateTarget(value, options);
const names = {
  visible:"표시", hidden:"숨김", focused:"포커스 유지", stable:"위치 유지",
  inViewport:"화면 안에 노출", value:"값 유지", atTop:"첫 행 표시", countMax:"요소 개수 제한",
};

export function custom(spec) {
  const mobile = spec.viewport === "mobile";
  const labels = {click:"클릭",fill:"입력",press:"키 누르기",scroll:"스크롤"};
  return {
    id:"local", version:"local", engine:"chromium", mobile, goal:spec.goal,
    title:"직접 지정한 화면", url:spec.url, note:"독립 정답이 없는 사용자 검사",
    viewport:mobile ? {width:390,height:844} : {width:1280,height:800},
    steps:spec.steps.map(s => [labels[s.action],s.selector,["press","scroll"].includes(s.action)?s.value:""].filter(Boolean).join(" · ")),
    checks:spec.checks,
    async act(page) {
      if (spec.auto) {
        const options=await choices(page);
        if (spec.steps.length!==1 || spec.steps[0].action!=="click" ||
            !options.some(c=>c.selector===spec.steps[0].selector)) {
          throw Error("탐색 대상이 변경되었습니다.");
        }
      }
      for (const s of spec.steps) {
        const el = s.selector ? page.locator("css="+s.selector) : null;
        if (s.action==="click") await el.click();
        else if (s.action==="press") await el.press(s.value);
        else if (s.action==="fill") await el.fill(s.value);
        else if (s.action==="scroll") {
          if (el) await el.evaluate((node,dy)=>node.scrollBy(0,dy),Number(s.value));
          else await page.evaluate(dy=>window.scrollBy(0,dy),Number(s.value));
        } else throw Error("허용되지 않은 조작입니다.");
      }
      await page.waitForTimeout(250);
    },
  };
}

// Keep the DOM snapshot small. Do not read input text, page URLs or HTML.
function snapshot() {
  const vv = window.visualViewport;
  const rect = e => {
    const b=e.getBoundingClientRect();
    return [b.x,b.y,b.width,b.height].map(Math.round);
  };
  const e=document.activeElement;
  const active=e && !["BODY","HTML"].includes(e.tagName);
  const editable=active && (e.matches("input:not([type=hidden]),textarea,select") || e.isContentEditable);
  const box=active? rect(e):null;
  const view=[vv?.offsetLeft||0,vv?.offsetTop||0,vv?.width||innerWidth,vv?.height||innerHeight].map(Math.round);
  let occluded=false;
  if (editable) {
    const [x,y,w,h]=box, [l,t,width,height]=view;
    const hit=document.elementFromPoint(x+w/2,y+h/2);
    occluded = x<l-1 || y<t-1 || x+w>l+width+1 || y+h>t+height+1 || !(hit && e.contains(hit));
  }
  return {
    viewport:view, focus:active?{tag:e.tagName,role:e.getAttribute("role")?.slice(0,30),box}:null,
    dialogs:document.querySelectorAll("dialog[open],[role=dialog],[aria-modal=true]").length,
    overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),
    occluded,
  };
}

function common(frame,errors) {
  const d=frame.focus?.box;
  return [
    {label:"처리되지 않은 페이지 오류",passed:errors===0,detail:errors+"건"},
    {label:"페이지 가로 넘침",passed:frame.overflow<=2,detail:frame.overflow+"px"},
    {label:"입력 중인 필드 가림",passed:!frame.occluded,
     detail:d?"포커스 영역 "+d.join(", ")+" · 보이는 범위 "+frame.viewport.join(", "):"포커스 없음"},
  ].map(x=>({...x,source:"common"}));
}

async function measure(page,check,original) {
  const {selector,kind,value}=check;
  const label=check.label || names[kind]+" · "+selector;
  const items=page.locator("css="+selector);
  const el=check.first ? items.first() : items;
  const count=await el.count();
  const result=(passed,detail)=>({label,passed,detail,source:"scenario"});
  if(kind==="countMax") return result(count<=Number(value),count+"개 / 상한 "+value+"개");
  if(kind==="hidden" && count===0) return result(true,"요소 없음");
  if(count!==1) return result(false,"일치하는 요소 "+count+"개");
  if(kind==="visible" || kind==="hidden") {
    const shown=await el.isVisible();
    return result(kind==="visible"?shown:!shown,shown?"표시됨":"숨김");
  }
  if(kind==="value") {
    const ok=(await el.inputValue())===String(value);
    return result(ok,ok?"일치":"불일치");
  }
  if(kind==="focused") {
    const ok=await el.evaluate(e=>e===e.ownerDocument.activeElement);
    return result(ok,ok?"포커스 유지":"포커스 없음");
  }
  if(kind==="atTop") {
    const y=await el.evaluate(e=>e.scrollTop);
    return result(Math.abs(y)<=1,"세로 스크롤 "+Math.round(y)+"px");
  }
  const box=await el.boundingBox();
  if(!box) return result(false,"화면 영역 없음");
  if(kind==="stable") {
    if (!original) return result(false,"조작 전 요소 없음");
    const change=Math.max(Math.abs(box.y-original.y),Math.abs(box.x-original.x));
    return result(change<=Number(value||16),"이동 거리 "+Math.round(change)+"px");
  }
  if(kind==="inViewport") {
    const ok=await el.evaluate(e=>{
      const b=e.getBoundingClientRect(),v=visualViewport;
      const x=b.left+b.width/2, y=b.top+b.height/2;
      return x>=v.offsetLeft && y>=v.offsetTop && x<v.offsetLeft+v.width &&
        y<v.offsetTop+v.height && e.contains(document.elementFromPoint(x,y));
    });
    return result(ok,"중심 좌표 "+Math.round(box.x+box.width/2)+", "+Math.round(box.y+box.height/2)+"px");
  }
  throw Error("지원하지 않는 검사입니다.");
}

async function frame(page,dir,id,stage) {
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  const obs=await page.evaluate(snapshot);
  const raw=await page.screenshot({type:"jpeg",quality:88,scale:"css",timeout:8000});
  await writeFile(join(dir,id+"-"+stage+".jpg"),raw,{mode:0o600});
  return {obs,sha:createHash("sha256").update(raw).digest("hex")};
}

export async function capture(browser,spec,id,dir,plan=null,discover=false) {
  const start=performance.now();
  let probeTime=0, probes;
  if(plan){
    if (plan.goal!==spec.goal || !Number.isFinite(plan.plan_ms)) throw Error("탐색 목표 불일치");
    const t=performance.now();
    probes=await import("./qa-probes.mjs");
    probeTime+=delta(t);
  }
  const url=await target(spec.url);
  const {mobile,viewport,engine}=spec;
  const context=await browser.newContext({viewport,isMobile:mobile,hasTouch:mobile,deviceScaleFactor:1,
    reducedMotion:"reduce",locale:"ko-KR",acceptDownloads:false,serviceWorkers:"block"});
  try {
    await context.route("**/*",route=>{
      const req=route.request(),dest=new URL(req.url());
      const allowed=dest.origin===new URL(url).origin && ["GET","HEAD","OPTIONS"].includes(req.method());
      return allowed ? route.continue() :route.abort("blockedbyclient");
    });
    await context.routeWebSocket("**/*",ws=>ws.close());
    const page=await context.newPage();
    let errors=0;
    page.on("pageerror",()=>errors++);
    page.setDefaultTimeout(4500);
    if(probes){
      const t=performance.now();
      await probes.install(page);
      probeTime+=delta(t);
    }
    const response=await page.goto(url,{waitUntil:"domcontentloaded",timeout:15000});
    if(!response?.ok() || new URL(page.url()).origin!==new URL(url).origin)
      throw Error("검사할 페이지 응답을 확인하세요.");
    const state=await spec.prepare?.(page);
    if (!spec.prepare) await page.waitForTimeout(250);
    await page.evaluate(()=>document.fonts.ready);
    if(discover) return await choices(page);
    const refs=new Map();
    let t=performance.now();
    for(const check of spec.checks.filter(c=>c.kind==="stable")){
      const el=page.locator("css="+check.selector);
      if(await el.count()===1) refs.set(check,await el.boundingBox());
    }
    let assert_ms=delta(t);
    t=performance.now();
    const initial=probes && await probes.observe(page);
    if(probes)probeTime+=delta(t);
    const before=await frame(page,dir,id,"before");
    await spec.act(page,state);
    const after=await frame(page,dir,id,"after");
    let probe;
    if(probes){
      t=performance.now();
      const final=await probes.observe(page);
      const decision=probes.verify(plan.kind,initial,final);
      probeTime+=delta(t);
      probe={kind:plan.kind,reason:decision.reason,defect:decision.defect,
             ms:Math.round(probeTime*100)/100,plan_ms:plan.plan_ms};
    }
    const checks=common(after.obs,errors);
    t=performance.now();
    for (const check of spec.checks) checks.push(await measure(page,spec.oracle ? {...check,first:true} : check,refs.get(check)));
    assert_ms+=delta(t);
    const browser_ms=Math.max(0,delta(start)-assert_ms-probeTime);
    // Freeze observations and assertions before a separate historical reproduction probe.
    const answer=spec.oracle ? await spec.oracle(page,state) : {defect:null,evidence:"정답을 지정하지 않은 로컬 검사입니다."};
    if(spec.oracle && typeof answer.defect!=="boolean") throw Error("재현 근거가 부족합니다.");
    return {id,scenario:spec.id,title:spec.title,goal:spec.goal,steps:spec.steps,note:spec.note||"",
      version:spec.version,engine,viewport,control:!!spec.control,checks,truth:answer.defect,evidence:answer.evidence,
      observations:{before:before.obs,after:after.obs},images:{before:before.sha,after:after.sha},
      ...(probe?{probe}:{}),browser_ms:Math.round(browser_ms*100)/100,assert_ms:Math.round(assert_ms*100)/100};
  } finally {await context.close();}
}

export async function launch(engine,proxy) {
  if (engine==="webkit") {
    const fallback=join(process.cwd(),"artifacts/foldqa/scenarios/pw-browsers/webkit-2405/pw_run.sh");
    const executablePath=!existsSync(webkit.executablePath()) && existsSync(fallback) ? fallback:undefined;
    return webkit.launch({executablePath});
  }
  return chromium.launch({chromiumSandbox:true,args:["--disable-quic","--disable-background-networking",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ...(proxy?["--proxy-server="+proxy,"--proxy-bypass-list=<-loopback>"]:[])]});
}

async function run(options,dir) {
  const browsers=new Map(), jobs=[];
  if(dir==="--plan" && !options.auto){
    const workflows=options.mode==="custom" ? [custom(options)] :
      (await import("../evaluation/fold_qa_scenarios.mjs")).scenarios;
    console.log(JSON.stringify(workflows.map(({goal,steps})=>({goal,steps}))));
    return;
  }
  let guard, startup=0;
  if(options.mode==="custom"){
    await target(options.url);
    guard=await createGuard(options.url,{appPort:Number(process.env.FRAMEPICK_PORT||4699),
      trackingPort:Number(process.env.FRAMEPICK_TRACKING_PORT||4807),localOnly:true,allowLocal:true});
    jobs.push(custom(options));
  }else{
    const {scenarios}=await import("../evaluation/fold_qa_scenarios.mjs");
    for(const [index,s] of scenarios.entries()){
      const ports=index%2?[...s.ports].reverse():s.ports;
      for(const port of ports){
        const build=options.fixtures.versions.find(b=>b.port===port);
        if(!build) throw Error("Fold 실험 서버가 필요합니다.");
        jobs.push({...s,url:new URL(s.path,build.url).href,version:build.revision.slice(0,7)});
      }
    }
  }
  const emit=x=>console.log(JSON.stringify(x));
  try{
    if(dir==="--plan"){
      if(options.mode!=="custom")throw Error("자동 탐색은 개발 서버에서만 사용할 수 있습니다.");
      const browser=await launch("chromium",guard.proxy);
      browsers.set("chromium",browser);
      emit(await capture(browser,jobs[0],"000",null,null,true));
      return;
    }
    emit({event:"planned",total:jobs.length});
    for(const [i,job] of jobs.entries()){
      if(!browsers.has(job.engine)){
        const start=performance.now();
        browsers.set(job.engine,await launch(job.engine,guard?.proxy));
        startup+=delta(start);
      }
      const id=String(i+1).padStart(3,"0");
      try{
        const row=await capture(browsers.get(job.engine),job,id,dir,options.plans?.[Math.floor(i/2)]);
        emit({event:"case",row});
      }catch(e){
        if(process.env.FRAMEPICK_QA_DEBUG==="1") console.error(e.stack);
        throw Error("시나리오 "+id+" 실행 중단 · "+(e.name==="TimeoutError"?"요소 응답 시간 초과":"주소, 조작 순서와 선택자를 확인하세요."));
      }
    }
    emit({event:"done",browser_ms:Math.round(startup*100)/100,
          engines:Object.fromEntries([...browsers].map(([engine,b])=>[engine,b.version()]))});
  } finally {
    await Promise.all([...browsers.values()].map(browser=>browser.close()));
    await guard?.close();
  }
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try{
    let input="";
    for await (const chunk of process.stdin) input+=chunk;
    await run(JSON.parse(input),process.argv[2]);
  }catch(e){
    if(process.env.FRAMEPICK_QA_DEBUG==="1") console.error(e.stack);
    const message=/^시나리오 /.test(e.message)? e.message:"브라우저와 검사할 로컬 서버를 확인하세요.";
    console.log(JSON.stringify({event:"failed",message}));
    process.exitCode=1;
  }
}
