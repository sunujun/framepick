// Only the live inventory can authorize a click. The same runtime drives discovery and replay.
import {createHash} from 'node:crypto';
import {menuState,menuVerdict} from './discovery-menu.mjs';
import {launch, target} from './qa.mjs';
import {inspect, verdict} from './journey.mjs';
import {createGuard} from './guard.mjs';
import {createInterface} from 'node:readline';
import {writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const allowedKeys=new Set(['Escape','Tab','Shift+Tab','ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End']);
export const selector='button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])';
const policy={allowLocal:true,localOnly:true,appPort:Number(process.env.FRAMEPICK_PORT||4699),trackingPort:Number(process.env.FRAMEPICK_TRACKING_PORT||4807)};
export const sig=c=>JSON.stringify([c.role,c.name,c.order]);

function annotate({selector,indices}){
  const nodes=document.querySelectorAll(selector);
  const clean=s=>(s||'').replace(/\s+/g,' ').trim().slice(0,65);
  const render=e=>!!e && e.getClientRects().length && getComputedStyle(e).visibility!=='hidden' &&
    !e.closest('[hidden],[inert],[aria-hidden="true"]') && getComputedStyle(e).opacity!=='0';
  const regions='[role=dialog],dialog,[role=alertdialog],[role=menu],[role=listbox],[popover],nav,aside,section,fieldset,[role=region]';
  const zone=e=>clean(e?.getAttribute('aria-label') || e?.getAttribute('aria-labelledby')?.split(' ').map(id=>document.getElementById(id)?.textContent).join(' ') ||
      e?.querySelector('h1,h2,h3,h4,legend,[role=heading]')?.textContent);
  const meta=indices.map(i=>{
    const e=nodes[i];
    const scope=e?.closest(regions);
    const hook=['data-testid','data-test','id','aria-controls'].find(k=>e?.getAttribute(k));
    const identity=hook && hook+'='+e.getAttribute(hook);
    return {identity,zone:zone(scope),popup:clean(e?.getAttribute('aria-haspopup')),inner:!!scope?.matches('dialog,[role=dialog],[role=alertdialog],[popover],[role=menu]')};
  });
  return {meta,surfaces:[...document.querySelectorAll('dialog,[role=dialog],[role=alertdialog],[role=menu],[role=listbox],[popover],:popover-open')]
      .filter(render).slice(0,12).map(zone),heading:clean(document.querySelector('main h1,h1')?.textContent)};
}

// Observe tab order from the active visual layer, including dialogs without a role.
function boundaries(){
  const ids=globalThis.__fpDiscoveryNodeIDs ??= new WeakMap();
  const token=e=>{
    if(!e||e===document.body)return 0;
    if(!ids.has(e))ids.set(e,(globalThis.__fpDiscoverySeq=(globalThis.__fpDiscoverySeq||0)+1));
    return ids.get(e);
  };
  const root=document.activeElement?.closest('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]')||document;
  function visible(el){
    const b=el.getBoundingClientRect();
    if(b.width<=1||b.height<=1||el.tabIndex<0||el.matches(':disabled')||el.closest('[inert],[hidden],[aria-hidden=true]'))return false;
    const center=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
    return center && el.contains(center);
  }
  const active=document.activeElement;
  const items=[...root.querySelectorAll('button,textarea,input,select,a[href],[tabindex],[contenteditable=true]')]
    .slice(0,500).filter(visible).sort((a,b)=>(a.tabIndex||1e7)-(b.tabIndex||1e7));
  const busy=[...document.querySelectorAll('[aria-busy=true],[role=status],[role=progressbar]')].some(e=>{
    const b=e.getBoundingClientRect();
    return b.width>=innerWidth*.7 && b.height>=innerHeight*.65 && e.contains(document.elementFromPoint(innerWidth/2,innerHeight/2));
  });
  return {index:items.indexOf(active),last:items.length-1,token:token(active),lastToken:token(items.at(-1)),busy,
    editing:!!active?.matches('input,textarea,[contenteditable=true]')};
}

export async function state(page){
  const s=await inspect(page);
  const {meta,...extra}=await page.evaluate(annotate,{selector,indices:s.controls.map(c=>c.index)});
  s.controls.forEach((c,i)=>{
    const {identity,...rest}=meta[i];
    Object.assign(c,rest);
    c.stable=identity ? createHash('sha256').update(c.role+' '+identity).digest('hex') : null;
  });
  return {...s,...extra,menu:await page.evaluate(menuState),boundary:await page.evaluate(boundaries)};
}

export function decision(rule,frames){
  const last=frames.at(-1), prior=frames.at(-2);
  const unknown={defect:null,reason:'확인할 화면 변화가 충분하지 않습니다.'};
  if(!prior)return unknown;
  if(rule.kind==='menu-return')return menuVerdict(frames);
  if(rule.kind==='wrap'){
    const b=prior.boundary;
    if(!b || b.index!==0 || b.last<1 || !b.lastToken)return unknown;
    const ok=last.boundary?.token===b.lastToken;
    return {defect:!ok,reason:'첫 항목에서 역방향 이동 · '+(ok?'마지막 항목 도달':'마지막 항목 미도달')};
  }
  if(rule.kind==='cancel-focus'){
    const name=last.focusText||last.focus;
    return {defect:!(/^(cancel|dismiss|no|back|취소|돌아가기|닫기|아니요)$/i).test(name),reason:'취소 동작으로 초점 이동 · '+(name||'문서 본문')};
  }
  if(rule.kind==='blur'){
    if(!prior.boundary?.editing)return unknown;
    const inPlace=last.controls.some(c=>c.name===prior.focus&&c.role==='input') &&
      last.layers>=prior.layers && last.dialogs>=prior.dialogs;
    return {defect:last.boundary.editing||!inPlace,reason:
      (inPlace?'입력 화면 유지':'입력 화면 사라짐')+' · '+(last.boundary.editing?'입력 포커스 유지':'입력 포커스 해제')};
  }
  if(rule.kind==='focus-return' && last.hasTrigger!==true)return unknown;
  if(rule.kind==='focus-inside'){
    if(!last.dialogs && !prior.dialogs)return unknown;
    return {defect:!last.focusInside,reason:'대화상자 안의 포커스 · '+(last.focusInside?'유지':'벗어남')};
  }
  if(rule.kind==='focus-move'){
    if(!prior.focus)return unknown;
    return {defect:!last.focus||prior.focus===last.focus,reason:'포커스 '+prior.focus+' → '+(last.focus||'문서 본문')};
  }
  if(rule.kind==='clean'){
    return {defect:!!last.errors||last.overflow>2,reason:'페이지 오류 '+last.errors+'건 · 가로 넘침 '+last.overflow+'px'};
  }
  if(rule.kind==='focus-return' && last.originFrame!=null){
    const start=frames[last.originFrame];
    const stuck=['dialogs','expanded','popovers'].some(k=>last[k]>start[k]);
    return {defect:!last.returned||stuck, reason:'포커스 '+(last.focus||'문서 본문')+' · 연 요소로 복귀 '+(last.returned?'확인':'실패')+(stuck?' · 열린 창이 남음':'')};
  }
  return verdict(rule,frames);
}

export async function openSession(url,opts,hooks={}){
  const validated=await target(url),origin=new URL(validated).origin;
  const guard=await createGuard(validated,policy);
  let browser,page,context,frames=[],errors=0,trigger,originFrame;
  const close=async()=>{try{await browser?.close()}finally{await guard.close()}};
  async function read(action,clicked,fragment){
    if(hooks.settle)await hooks.settle(page,action,opts.patience);
    else await page.waitForTimeout(action?460:560);
    if(new URL(page.url()).origin!==origin)throw Error('route origin');
    const arrived=fragment && hooks.arrival ? await hooks.arrival(page,fragment) : null;
    const s=await state(page), prior=frames.at(-1);
    if(arrived!==null)Object.defineProperty(s,'arrived',{value:arrived});
    if(clicked && (!trigger||['dialogs','expanded','popovers','layers'].some(k=>prior[k]<s[k]))){
      trigger=clicked;
      originFrame=frames.length-1;
    }
    s.errors=errors;
    s.action=action;
    s.hasTrigger=!!trigger;
    s.originFrame=originFrame;
    s.returned=trigger?await trigger.evaluate(el=>el===document.activeElement).catch(()=>false):false;
    s.focusInside=await page.evaluate(()=>!!document.activeElement?.closest('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]'));
    frames.push(s);
    return s;
  }
  async function reset(){
    await context?.close();
    errors=0;trigger=null;originFrame=null;frames=[];
    const {width,height}=opts;
    context=await browser.newContext({viewport:{width,height},locale:'en-US',isMobile:width<=500,hasTouch:width<=500,
      deviceScaleFactor:1,reducedMotion:'reduce',serviceWorkers:'block',acceptDownloads:false});
    await context.route('**/*',route=>{
      const req=route.request();
      return new URL(req.url()).origin===origin && ['GET','HEAD','OPTIONS'].includes(req.method()) ?
        route.continue():route.abort('blockedbyclient');
    });
    await context.routeWebSocket('**/*',ws=>ws.close());
    page=await context.newPage();
    context.on('page',p=>p.close().catch(()=>{}));
    page.on('pageerror',()=>errors++);
    page.on('dialog',d=>d.dismiss().catch(()=>{}));
    page.setDefaultTimeout(4100);
    const response=await page.goto(validated,{waitUntil:'domcontentloaded',timeout:13000});
    if(!response?.ok())throw Error('route start');
    return read(null);
  }
  async function step(value,stable,replaying=false){
    if(!frames.length||frames.length>6||typeof value!=='string')throw Error('route length');
    if(value.startsWith('key:')){
      const name=value.slice(4);
      if(!allowedKeys.has(name))throw Error('route key');
      await page.keyboard.press(name);
      return read({type:'press',name,sig:value});
    }
    const seen=frames.at(-1).controls;
    if(replaying && hooks.rebind && !value.startsWith("key:")){
      value=hooks.rebind(seen,value,stable);
    }else if(stable){
      const matches=seen.filter(c=>c.stable===stable);
      if(matches.length!==1)throw Error('route identity changed');
      value=sig(matches[0]);
    }
    if(replaying && !hooks.rebind && !stable && !seen.some(c=>sig(c)===value)){
      // Only an unambiguous disclosure control may lose a label qualifier.
      const [role,name,order]=JSON.parse(value);
      const simplify=label=>label.toLowerCase().replace(/\b(toggle|open|mobile|desktop)\b/g,' ').replace(/\s+/g,' ').trim();
      if(role==='button' && order===1 && /\b(?:open|toggle)\b/i.test(name) && simplify(name)){
        const aliases=seen.filter(c=>c.role===role && c.expanded!==null && simplify(c.name)===simplify(name));
        if(aliases.length===1)value=sig(aliases[0]);
      }
    }
    const old=seen.find(c=>sig(c)===value);
    const current=await state(page);
    if(replaying && hooks.rebind){
      await hooks.identify(page,current);
      if(hooks.rebind(current.controls,value,stable)!==value)throw Error('route identity changed');
    }
    const c=current.controls.find(c=>sig(c)===value);
    if(!old||!c||c.total!==old.total||c.stable!==old.stable)throw Error('route changed');
    const handle=await page.locator(selector).nth(c.index).elementHandle();
    const fresh=await inspect(page);
    if(!fresh.controls.some(a=>a.index===c.index && sig(a)===value))throw Error('route changed');
    const fragment=c.role==='link' && hooks.prepareLink ? await hooks.prepareLink(handle) : null;
    await handle.click({timeout:3000});
    return read({type:'click',name:c.name,sig:value},handle,fragment);
  }
  try{
    browser=await launch('chromium',guard.proxy);
    return {close,reset,step,get page(){return page},get frames(){return frames}};
  }catch(e){await close();throw e}
}

async function capture(env,s,observe){
  const bytes=await env.page.screenshot({type:'jpeg',quality:84,scale:'css',timeout:6500});
  if(observe)await observe(env.page,s,bytes);
  return bytes;
}

export async function replay(url,plan,{observe,decide=decision,...hooks}={}){
  if(!Array.isArray(plan.route)||!plan.route.length||plan.route.length>6)throw Error('route length');
  const env=await openSession(url,plan,hooks);
  try{
    const first=await env.reset();
    if(observe)await capture(env,first,observe);
    for(const [i,action] of plan.route.entries()){
      const s=await env.step(action,plan.stable?.[i],true);
      if(observe)await capture(env,s,observe);
    }
    const result=decide(plan.rule,env.frames);
    if(result.defect==null)throw Error('inconclusive');
    return result;
  } finally {await env.close()}
}

export async function main(dir,{observe,decide=decision,...hooks}={}){
  const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
  let env;
  try{
    for await(const line of lines){
      const cmd=JSON.parse(line);
      if(cmd.op==='start'&&!env)env=await openSession(cmd.url,cmd,hooks);
      if(cmd.op==='stop'){
        const result=decide(cmd.rule,env.frames);
        console.log(JSON.stringify(result));return;
      }
      if(!/^\d{3}$/.test(cmd.id))throw Error('invalid id');
      const s=cmd.op==='step'?await env.step(cmd.sig):await env.reset();
      s.image=cmd.id+'-'+(env.frames.length-1)+'.jpg';
      const bytes=await capture(env,s,observe);
      await writeFile(join(dir,s.image),bytes,{mode:0o600});
      console.log(JSON.stringify(s));
    }
  }finally{lines.close();await env?.close()}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)
  main(process.argv[2]).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저 경로를 끝까지 실행하지 못했습니다.'}));process.exitCode=1;
  });
