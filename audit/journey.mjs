// Browser-side primitives. No selectors or code from the model are executed.
import {launch,target} from "./qa.mjs";
import {createGuard} from "./guard.mjs";
import {createInterface} from "node:readline";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {writeFile} from "node:fs/promises";
import {install,observe,verify} from "./qa-probes.mjs";

const controls='button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])';
const keys=['Escape','Tab','Shift+Tab','ArrowDown','ArrowUp','ArrowRight','ArrowLeft','Home','End'];
// Capture labels and control identities, never input values, page source or URLs.
function inventory(selector){
  const clean=s=>(s||'').replace(/\s+/g,' ').trim().slice(0,72);
  const name=el=>clean(el.getAttribute('aria-label')||
    el.getAttribute('aria-labelledby')?.split(' ').map(id=>document.getElementById(id)?.textContent).join(' ')||
    el.labels?.[0]?.textContent||el.innerText||el.getAttribute('placeholder')||
    el.getAttribute('title')||el.querySelector('img')?.getAttribute('alt'));
  const visible=el=>{
    const b=el.getBoundingClientRect();
    return b.width>1&&b.height>1&&getComputedStyle(el).visibility==='visible'&&
      !el.closest('[hidden],[inert],[aria-hidden=true]')&&getComputedStyle(el).opacity!=='0';
  };
  const active=document.activeElement;
  const focus=active && active!==document.body ? name(active)||active.tagName : '';
  const focusRole=active?.getAttribute('role')||
    ({BUTTON:'button',A:'link',INPUT:'textbox',TEXTAREA:'textbox'})[active?.tagName]||'';
  const focusText=active?.matches('button,a,[role=button],[role=link],[role=tab]') ? clean(active.innerText) : '';
  const items=[],labels=new Set(),counts=new Map();
  const deny=/delete|remove|save|submit|upload|send|publish|confirm|subscribe|purchase|buy|pay\b|checkout|download|log\s*(in|out)|sign\s*(in|out)|\breset\b|trash|create|discard|destroy|logout|delete|실행|삭제|제거|결제|구매|전송|초기화|업로드|다운로드|저장|제출|로그인|로그아웃|가입|구독|탈퇴|등록|발송/i;
  const all=[...document.querySelectorAll(selector)].slice(0,650);
  for(const [index,e] of all.entries()){
    if(!visible(e))continue;
    const label=name(e);
    const rect=e.getBoundingClientRect();
    const centerX=rect.x+rect.width/2,centerY=rect.y+rect.height/2;
    const onScreen=centerX>=0&&centerX<innerWidth&&centerY>=0&&centerY<innerHeight;
    if(onScreen && !e.contains(document.elementFromPoint(centerX,centerY)))continue;
    if(!label)continue;
    labels.add(label);
    if(deny.test(label)||e.matches(':disabled,[formaction],[download],[target="_blank"],[aria-disabled=true]')||
       e.closest('[contenteditable=true]')||e.matches('button[type=submit],button[type=reset]')||
       (e.form&&e.tagName==='BUTTON'&&e.type!=='button'))continue;
    if(e.href){
      let u;
      try{u=new URL(e.href, location.href)}catch{continue}
      if(u.origin!==location.origin||u.username||u.password||u.protocol!=='http:'||
        deny.test(u.pathname)||u.search&&u.search!==location.search)continue;
    }
    const role=e.getAttribute('role')|| (e.tagName==='A'?'link':e.tagName==='INPUT'?'input':'button');
    const key=role+' '+label,n=(counts.get(key)||0)+1;counts.set(key,n);
    items.push({index,name:label,role,order:n,expanded:e.getAttribute("aria-expanded"),onScreen});
  }
  for(const it of items)it.total=counts.get(it.role+' '+it.name);
  for(const el of [...document.querySelectorAll('label,h1,h2,h3,legend,[role=heading]')].slice(0,80))
    if(visible(el)&&name(el))labels.add(name(el));
  const count=s=>[...document.querySelectorAll(s)].filter(visible).length;
  const overlays=count('[role=menu],dialog[open],[role=dialog],[aria-modal=true],[role=alertdialog]');
  const dismiss=items.filter(it=>it.onScreen && /^(close|dismiss|닫기)( |$)/i.test(it.name)).length;
  return {layers:overlays+dismiss,controls:items.slice(0,120),focus,focusRole,focusText,visible:[...labels].slice(0,170),
    dialogs:count('dialog[open],[role=dialog],[aria-modal=true],[role=alertdialog]'),
    expanded:count('[aria-expanded=true]'),popovers:count(':popover-open'),
    overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth)};
}
export const inspect=page=>page.evaluate(inventory,controls);
const norm=s=>(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
export function verdict(rule,frames){
  const last=frames.at(-1),prev=frames.slice(0,-1),first=frames[0];
  const outcome=(defect,reason)=>({defect,reason});
  const unknown=outcome(null,'판정할 수 있는 화면 근거가 부족합니다.');
  const label=norm(rule.target),text=rule.target||'';
  const same=s=>!!label&&(' '+norm(s)+' ').includes(' '+label+' ');
  const has=s=>s.visible.some(same);
  const focus='현재 포커스 '+(last.focus||'문서 본문');
  const hasPanel=f=>f.layers>first.layers||f.dialogs>first.dialogs||f.expanded>first.expanded;
  const seen=prev.some(hasPanel);
  // Closing a child can leave the parent on screen. Compare to the open
  // state immediately before the final event rather than counting all layers.
  const prior=prev.at(-1);
  const closed=seen && (['layers','dialogs','expanded','popovers'].some(
    k=>prior[k]>first[k] && last[k]<prior[k]) || !hasPanel(last));
  switch(rule.kind){
    case 'focus':{
      if(!label)return unknown;
      const role=norm(last.focusRole);
      const suffixes=({button:['button','버튼'],link:['link','링크'],textbox:['field','input','입력란']})[role] || [];
      // An explicit role hint may qualify the name. Never accept a substring
      // on an unrelated control or a matching name on the wrong role.
      const matches=[last.focus,last.focusText].some(value=>{
        const n=norm(value);
        return n && (label===n || suffixes.some(h=>label===n+' '+h));
      });
      return outcome(!matches,focus+' · 기대 '+text);
    }
    case 'focus-return':{
      const trigger=frames.slice(1).find(f=>f.action?.type==='click')?.action;
      if(!trigger)return unknown;
      return outcome(!last.returned||last.dialogs>first.dialogs||last.expanded>first.expanded,
        focus+' · 처음 연 요소 '+trigger.name+' · 복귀 '+(last.returned?'확인':'안 됨'));
    }
    case 'inside-dialog':{
      const nested=prior && (prior.popovers>first.popovers || prior.dialogs>first.dialogs+1);
      if(!nested)return unknown;
      return outcome(!last.dialogs||last.popovers>first.popovers||last.dialogs>first.dialogs+1,'열린 대화상자 '+last.dialogs+'개 · 팝오버 '+last.popovers+'개');
    }
    case 'dialog-open':return outcome(!last.dialogs,'열린 대화상자 '+last.dialogs+'개');
    case 'dialog-closed':return !seen?unknown:outcome(!closed,!closed?"추가된 창이 남아 있음":"창이 닫힘");
    case 'expanded':return outcome(last.expanded<=first.expanded&&!last.dialogs,'펼친 요소 '+last.expanded+'개 · 대화상자 '+last.dialogs+'개');
    case 'collapsed':return !seen?unknown:outcome(!closed,'펼친 요소 '+last.expanded+'개 · 메뉴·창·닫기 버튼 '+last.layers+'개');
    case 'visible': case 'hidden':{
      if(!label||rule.kind==='hidden'&&!prev.some(has))return unknown;
      return outcome(has(last)!==(rule.kind==='visible'),text+' · '+(has(last)?'표시됨':'보이지 않음'));
    }
    default:return unknown;
  }
}
const signature=c=>JSON.stringify([c.role,c.name,c.order]);
const policy={allowLocal:true,localOnly:true,appPort:Number(process.env.FRAMEPICK_PORT||4699),trackingPort:Number(process.env.FRAMEPICK_TRACKING_PORT||4807)};
async function run(dir){
  const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
  const send=x=>console.log(JSON.stringify(x));
  let guard,browser,page,origin,trigger,mode,errors=0,begin;
  const frames=[];
  try{
    for await(const line of lines){
      const cmd=JSON.parse(line);
      let action;
      if(cmd.op==='start'&&!page){
        const url=await target(cmd.url);
        origin=new URL(url).origin;
        mode=cmd.mode;
        guard=await createGuard(url,policy);
        browser=await launch('chromium',guard.proxy);
        const viewport={width:cmd.width,height:cmd.height};
        const context=await browser.newContext({viewport,locale:'en-US',isMobile:cmd.width<=500,
          hasTouch:cmd.width<=500,deviceScaleFactor:1,reducedMotion:'reduce',serviceWorkers:'block',acceptDownloads:false});
        await context.route('**/*',route=>{
          const req=route.request();
          return new URL(req.url()).origin===origin&&['GET','HEAD','OPTIONS'].includes(req.method()) ?
            route.continue():route.abort('blockedbyclient');
        });
        await context.routeWebSocket('**/*',ws=>ws.close());
        page=await context.newPage();
        context.on('page',p=>p.close().catch(()=>{}));
        page.on('pageerror',()=>errors++);
        page.on('dialog',d=>d.dismiss().catch(()=>{}));
        page.setDefaultTimeout(4800);
        if(mode==='guided')await install(page);
        const response=await page.goto(url,{waitUntil:'domcontentloaded',timeout:13000});
        if(!response?.ok()) throw Error('page');
      }else if(cmd.op==='stop'){
        if(!page||!frames.length)throw Error('missing');
        let decision;
        if(mode==='guided')decision=verify(cmd.kind,begin,await observe(page));
        else decision=verdict(cmd.rule,frames);
        send({...decision,errors,overflow:frames.at(-1).overflow});
        return;
      }else if(cmd.op==='oracle'&&mode==='reference'){
        // Only reachable by the separate evaluation driver. No new check is
        // available to the agent and nothing from the model is imported.
        if(!/^(?:[abcde](?:\/fresh(?:\/folio)?)?)$/.test(cmd.group))throw Error('invalid group');
        const m=await import('../artifacts/journeys/'+cmd.group+'/oracle.mjs');
        send(await m.evaluate(page,cmd.id));
        return;
      }else if(cmd.op==='step'&&page&&frames.length<=8){
        const state=frames.at(-1);
        const script=mode==='reference'||mode==='guided';
        const key=cmd.key;
        if(key&&keys.includes(key)){
          await page.keyboard.press(key);action={type:'press',name:key,sig:'key:'+key};
        }else{
          const current=await inspect(page);
          let loc,c;
          if(script){
            loc=page.locator('css='+cmd.selector);
            if(cmd.nth!=null)loc=loc.nth(cmd.nth);
            else loc=loc.first();
            const index=await loc.evaluate((el,s)=>[...document.querySelectorAll(s)].indexOf(el),controls);
            c=current.controls.find(x=>x.index===index);
            if(!c)throw Error('not allowed');
          }else{
            const selected=state.controls[cmd.index];
            c=current.controls.find(x=>x.index===selected?.index);
            if(!c||signature(c)!==signature(selected))throw Error('control changed');
            loc=page.locator(controls).nth(c.index);
          }
          if(!trigger)trigger=await loc.elementHandle();
          await loc.click({timeout:3200});
          action={type:'click',name:c.name,sig:signature(c)};
        }
      }else throw Error('unexpected request');
      await page.waitForTimeout(action?460:560);
      if(new URL(page.url()).origin!==origin)throw Error('left origin');
      const state=await inspect(page);
      state.returned=trigger?await trigger.evaluate(el=>el===document.activeElement).catch(()=>false):false;
      state.action=action;
      if(mode==='guided'&&!frames.length)begin=await observe(page);
      if(mode==='agent'||mode==='guided'){
        if(!/^\d{3}$/.test(cmd.id))throw Error('invalid id');
        const name=cmd.id+'-'+frames.length+'.jpg';
        const bytes=await page.screenshot({type:'jpeg',quality:84,scale:'css',timeout:6500});
        await writeFile(join(dir,name),bytes,{mode:0o600});
        state.image=name;
      }
      frames.push(state);send(state);
    }
  }finally{lines.close();await browser?.close();await guard?.close()}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  run(process.argv[2]).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 동작을 완료하지 못했습니다.'}));process.exitCode=1;
  });
}
