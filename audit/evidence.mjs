// Production probes and generated tests must use exactly the same observation and verdict.
import {pathToFileURL} from 'node:url';
import {main, replay as play} from './discovery.mjs';
import {observe, crossCheck} from './recovery.mjs';

// A bounded early exit for stable Tab movement. Preserve the full wait for activation, initial
// hydration, unstable geometry, pending transitions, or an asynchronous focus/scroll handler.
async function settle(page, action) {
  if (action?.type !== 'press' || !['Tab', 'Shift+Tab'].includes(action.name)) {
    await page.waitForTimeout(action ? 460 : 560);
    return;
  }
  await page.evaluate(async () => {
    const start = performance.now();
    const sample = () => {
      const e = document.activeElement;
      const r = e?.getBoundingClientRect();
      return [e, scrollX, scrollY, r?.x, r?.y, r?.width, r?.height, document.body?.scrollHeight];
    };
    let prev = sample(), steady = 0;
    while (performance.now() - start < 460) {
      await new Promise(resolve => setTimeout(resolve, 45));
      const now = sample();
      const moving = document.getAnimations().some(a => a.playState === 'running' &&
        Number.isFinite(a.effect?.getComputedTiming().endTime));
      if (now.every((v,i) => v === prev[i]) && !moving && document.readyState === 'complete') steady++;
      else steady = 0;
      if (steady >= 4 && now[0] && now[0] !== document.body) break;
      prev = now;
    }
  });
}

// Return counters and focus membership only. Ignore fixed headers, toolbars, toasts and
// obstructed background panels. A geometric fallback must cover the centre and contain controls.
function modalState() {
  const shown = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
    !el.closest('[inert],[hidden],[aria-hidden=true]') && el.getClientRects().length;
  const semantic = [...document.querySelectorAll('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]')].filter(shown);
  const layers = new Set(semantic);
  if (!semantic.length) {
    const center = document.elementFromPoint(innerWidth/2,innerHeight/2);
    for (let e = center; e && e !== document.body; e = e.parentElement) {
      const b = e.getBoundingClientRect();
      if (b.width < innerWidth*.4 || b.height < innerHeight*.35 || getComputedStyle(e).position !== 'fixed'
          || !shown(e) || e.matches('nav,header,[role=navigation]')) continue;
      if (e.querySelector('button,[role=button],input,textarea')) layers.add(e);
      break;
    }
  }
  const layer = [...layers].at(-1);
  return {count:layers.size, inside:!!layer?.contains(document.activeElement)};
}

async function inspect(page, frame, bytes) {
  await observe(page,frame,bytes);
  frame.modal = await page.evaluate(modalState);
  // Passive controls are available to focus assertions only. They are never allowed clicks.
  if(!frame.action)frame.passive=await page.evaluate(()=>{
    const nodes=[...document.querySelectorAll('a:not([href]),[onclick],[role=link],[role=button],[tabindex="-1"]')];
    return nodes.slice(0,250).flatMap((el,i)=>{
      if((el.tabIndex>=0 && !el.matches('a:not([href]):not([tabindex])')) || el.matches(':disabled,[aria-disabled=true]') || el.closest('[hidden],[inert],[aria-hidden=true]'))return [];
      const b=el.getBoundingClientRect();
      if(b.width<2||b.height<2||!el.checkVisibility({opacityProperty:true,visibilityProperty:true})
        || !el.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))return [];
      const name=(el.getAttribute('aria-label')||el.innerText||el.title||'').trim().replace(/\s+/g,' ').slice(0,72);
      if(!name)return [];
      const side=!!el.closest('aside,[role=complementary]');
      const area=el.closest('aside,header,main,footer,nav')?.tagName||'';
      const role=el.getAttribute('role')||(el.tagName==='A'?'link':'button');
      return [{passive:true,name,side,role,area,front:true,hidden:false,blocked:false,position:-1-i}];
    });
  });
}

// Keep the href in this process. Never send selectors, URLs, location hashes or page text
// to the model. Navigation probes may only read the destination of a permitted real link.
async function prepareLink(handle) {
  return handle.evaluate(el => {
    if (el.tagName !== 'A' || el.origin !== location.origin) return null;
    if(el.pathname!==location.pathname || el.search!==location.search)return {path:el.pathname};
    if(!el.hash)return null;
    try {return decodeURIComponent(el.hash.slice(1));} catch {return null;}
  });
}

async function arrival(page, fragment) {
  if (!fragment) return null;
  if(typeof fragment==='object'){
    return page.evaluate(async path=>{
      const visible = e=>{
        if(!e?.checkVisibility({visibilityProperty:true,opacityProperty:true}) ||
           e.closest('[hidden],[inert],[aria-hidden=true]'))return false;
        const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
        return b.width>1 && b.height>1 && e.contains(document.elementFromPoint(x,y));
      };
      const until=performance.now()+1250;
      if(location.pathname!==path)return null;
      let heading=false,filters=false;
      do {
        const h=[...document.querySelectorAll('h1,[role=heading][aria-level="1"]')].filter(visible);
        heading=h.length===1 && !!h[0].innerText.trim();
        // Inspect controls and semantic attributes; never transmit paths, input values or text.
        filters=[...document.querySelectorAll('button,select,[role=combobox],[role=tab],[role=checkbox]')]
          .some(el=>visible(el)&&[el,el.parentElement].some(n=>n&&
            /filter|categor|facets?|필터|카테고리/i.test([n.className,n.id,n.getAttribute('aria-label'),
              ...n.getAttributeNames()].join(' '))));
        if(heading&&filters)break;
        await new Promise(r=>setTimeout(r,100));
      }while(performance.now()<until);
      return {heading,filters};
    },fragment.path);
  }
  return page.evaluate(async id => {
    const until = performance.now()+1850;
    let stable = 0, previous = null;
    do {
      const root = document.getElementById(id);
      const label = root?.getAttribute('aria-labelledby')?.split(/\s+/)[0];
      const target = (label && document.getElementById(label)) ||
        root?.querySelector('h1,h2,h3,h4,[role=heading]') || root;
      if (target && target.checkVisibility({visibilityProperty:true,opacityProperty:true})
          && !target.closest('[hidden],[inert],[aria-hidden=true]')) {
        const r = target.getBoundingClientRect();
        const t = Math.max(0,r.top), b = Math.min(innerHeight,r.bottom);
        const l = Math.max(0,r.left), h = Math.min(innerWidth,r.right);
        const hit = b-t>1 && h-l>1 && target.contains(document.elementFromPoint((l+h)/2,(t+b)/2));
        const done = !target.getAnimations().some(a=>a.playState==='running' && Number.isFinite(a.effect?.getComputedTiming().endTime));
        if (hit && done && previous !== null && Math.abs(r.top-previous)<1) stable++;
        else stable=0;
        if(stable>=2)return true;
        previous=r.top;
      } else stable=0;
      await new Promise(resolve=>setTimeout(resolve,60));
    } while(performance.now()<until);
    return false;
  }, fragment);
}

export function decide(rule,frames) {
  const last=frames.at(-1), prior=frames.at(-2);
  const unknown=reason=>({defect:null,reason,visual:{status:'insufficient',reason}});
  const confirmed=(defect,reason)=>({defect,reason,visual:{status:'confirmed',reason}});
  if (!prior) return unknown('검사에 필요한 조작이 없습니다.');
  if (rule.kind==='arrival') {
    const required=rule.target.split(',');
    if (last.arrived && typeof last.arrived==='object'){
      if(required.includes('filters') && !last.arrived.filters)
        return confirmed(true,'목적지에서 요청한 필터를 사용할 수 없습니다.');
      if(!last.arrived.heading)return unknown('목적지를 나타내는 제목을 특정할 수 없습니다.');
    }else if (typeof last.arrived!=='boolean')return unknown('링크의 목적지를 식별하지 못했습니다.');
    else if (required.includes('filters'))return unknown('이동한 영역에서 필터를 확인하지 못했습니다.');
    if (!last.arrived)return confirmed(true,'선택한 링크의 목적지가 화면에 나타나지 않았습니다.');
    const close=crossCheck({kind:'collapsed',target:''},frames);
    if (close.visual?.status==='conflict')return close;
    if (close.defect===true)return confirmed(true,'목적지에 도착했지만 메뉴가 열려 있습니다.');
    if (required.includes('close') && close.defect===null)return unknown('목적지에 도착했지만 메뉴 상태가 불분명합니다.');
    return confirmed(false,close.defect===false?'목적지가 보이고 메뉴가 닫혔습니다.':'선택한 링크의 목적지가 화면에 보입니다.');
  }
  if(rule.kind==='focus-bound'){
    const target=JSON.parse(rule.target);
    if(target.passive){
      const matches=c=>c.name.toLowerCase()===target.name.toLowerCase()&&c.role===target.role&&
        (!target.side||c.side)&&c.front&&!c.hidden;
      const candidates=[...(frames[0].passive||[]),...frames[0].paint.stops].filter(matches);
      if(candidates.length!==1)return unknown('초기 화면에서 키보드 대상을 하나로 특정하지 못했습니다.');
      const active=last.paint.focused;
      const ok=active && matches(active);
      return confirmed(!ok,ok?'요청한 요소에 포커스가 도착했습니다.':
        '키보드 이동 대상 '+target.name+' · 실제 '+(last.focus||'문서 본문'));
    }
  }
  const base=crossCheck(rule,frames);
  const start=frames.slice(0,-2).reverse().find(f=>f.modal?.count===0) || frames[last.originFrame??0];
  if (!start?.modal || !prior.modal || !last.modal || prior.modal.count!==1 || start.modal.count!==0) return base;
  if(rule.kind==='focus-inside'){
    if(last.modal.count>1)return unknown('겹쳐 열린 창 중 포커스의 소속을 확인하기 어렵습니다.');
    return confirmed(!last.modal.inside,last.modal.inside?'열린 창 안에서 포커스가 이동했습니다.':'키 입력 후 포커스가 창 안에 없습니다.');
  }
  if(['collapsed','focus-return'].includes(rule.kind) && base.visual?.status!=='conflict'){
    const stuck=last.modal.count>0;
    if(rule.kind==='focus-return'&&!last.hasTrigger)return unknown('창을 연 요소를 확인하지 못했습니다.');
    const failed=rule.kind==='focus-return'&&!last.returned;
    if(base.visual?.status==='confirmed' && base.defect !== (stuck||failed)){
      return {defect:null,reason:'창과 내부 요소의 관측이 다릅니다.',visual:{status:'conflict',reason:base.reason}};
    }
    return confirmed(stuck||failed,(stuck?'대화상자가 남아 있습니다.':'대화상자가 닫혔습니다.')+
      (rule.kind==='focus-return'?(failed?' 포커스 복귀 실패':' 포커스 복귀 확인'):''));
  }
  return base;
}

export const hooks={observe:inspect,decide,settle,prepareLink,arrival};
export const replay=(url,plan)=>play(url,plan,hooks);
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  main(process.argv[2],hooks).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 동작 근거를 확인하지 못했습니다.'}));
    process.exitCode=1;
  });
}
