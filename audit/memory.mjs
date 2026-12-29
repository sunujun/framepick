// Used only after an inconclusive first attempt. The click guard and verdict
// are shared with the first pass and with generated Playwright regressions.
import {pathToFileURL} from 'node:url';
import {main, replay as play} from './discovery.mjs';
import {hooks as original} from './resilient.mjs';

function blockingLayer(initial) {
  const hits=new Map();
  for (const x of [.12,.4,.5,.6,.88]) for (const y of [.15,.4,.5,.6,.85]) {
    const point=document.elementFromPoint(innerWidth*x,innerHeight*y);
    for (let e=point;e && e!==document.body;e=e.parentElement) {
      if (e.matches('nav,header,footer,main,[role=navigation],[role=main],[aria-hidden=true],[inert]')) continue;
      const style=getComputedStyle(e);
      if (!['fixed','absolute'].includes(style.position) ||
          (style.position==='absolute' && !(parseFloat(style.zIndex)>0))) continue;
      if (!e.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
      const rect=e.getBoundingClientRect();
      if (rect.width<innerWidth*.25 || rect.height<innerHeight*.25) continue;
      hits.set(e,(hits.get(e)||0)+1);
    }
  }
  // Ignore panels that were already covering the same area on entry.
  if (initial) {
    globalThis.__fpSeenLayers=new WeakSet(hits.keys());
    return null;
  }
  const layers=[...hits].filter(([e,n])=>{
    if (n<4 || !globalThis.__fpSeenLayers || globalThis.__fpSeenLayers.has(e)) return false;
    const actions=[...e.querySelectorAll('button,input,select,textarea,[role=button],a[href]')].filter(el=>{
      const b=el.getBoundingClientRect();
      return b.width>2 && b.height>2 && el.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));
    });
    return actions.length>0 && (e.querySelector('h1,h2,h3,[role=heading],form,[aria-label]') ||
      actions.some(el=>el.matches('input,select,textarea')) || actions.length>=2);
  }).map(([e])=>e);
  const roots=layers.filter(e=>!layers.some(p=>p!==e && p.contains(e)));
  if (roots.length!==1) return null;
  const layer=roots[0];
  return {heading:layer.querySelector('h1,h2,h3,[role=heading]')?.innerText?.trim().slice(0,65),
          inside:layer.contains(document.activeElement)};
}

function inspectNotice() {
  const roots=new Set();
  const label=/(?:\bcookies?\b|\bconsent\b|\bprivacy\b|\bnotice\b|쿠키|개인정보|동의|배너)/i;
  const consent=/(?:\bcookies?\b|\bconsent\b|쿠키|동의)/i;
  for(const action of [...document.querySelectorAll('button,[role=button],a[href]')].slice(0,400)){
    const b=action.getBoundingClientRect();
    if (b.width<2 || b.height<2 || !action.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2))) continue;
    for (let e=action;e && e!==document.body;e=e.parentElement){
      if (!['fixed','sticky'].includes(getComputedStyle(e).position) && !e.matches('[role=dialog],[role=alertdialog],dialog[open]'))continue;
      if (!e.checkVisibility({visibilityProperty:true,opacityProperty:true}) ||
          e.matches('header,nav,[role=navigation]') || e.closest('[aria-hidden=true],[inert]')) continue;
      if (label.test((e.getAttribute('aria-label')||'')+' '+e.innerText.slice(0,1200))) {
        roots.add(e);
        break;
      }
    }
  }
  return {count:roots.size,consent:roots.size===1 && consent.test([...roots][0].innerText.slice(0,1200))};
}

export function decide(rule,frames) {
  const failed=reason=>({defect:null,reason,visual:{status:'insufficient',reason}});
  const checked=(defect,reason)=>({defect,reason,visual:{status:'confirmed',reason}});
  if(rule.kind==='expanded' && rule.target.startsWith('{')){
    const {kind,name}=JSON.parse(rule.target);
    const [before,after]=frames;
    if(frames.length!==2 || after.action?.type!=='click' || before.boundary.busy || after.boundary.busy ||
       before.modal.count || after.modal.count>1)return failed('열기 전후의 화면을 대조할 수 없습니다.');
    const norm=s=>s.normalize('NFKC').toLowerCase().trim().replace(/\s+/g,' ');
    const matches=f=>f.paint.stops.filter(c=>c.front && !c.hidden && !c.blocked &&
      (kind==='link'?c.role==='link':['input','searchbox','textbox'].includes(c.role)) && norm(c.name)===norm(name));
    if(kind==='link'||kind==='field'){
      const targets=matches(after);
      if(matches(before).length || targets.length>1)return failed('새로 열린 대상을 구분할 수 없습니다.');
      if(kind==='field' && targets.length && (!after.modal.count || !targets[0].inScope))
        return failed('입력란이 열린 창 안에 있는지 확인할 수 없습니다.');
      return checked(!targets.length, name+(targets.length?' 항목이 나타났습니다.':' 항목이 보이지 않습니다.'));
    }
    if(kind==='dialog'){
      const found=after.modal.count===1;
      const added=after.paint.stops.some(c=>c.front && !before.paint.stops.some(b=>b.front && b.name===c.name));
      if(!found && added)return failed('새 요소와 창의 소속을 확인하지 못했습니다.');
      return checked(!found,found?'창이 열렸습니다.':'클릭 후 창이 열리지 않았습니다.');
    }
    return failed('대조 조건을 확인하지 못했습니다.');
  }
  if(rule.kind==='focus-inside' && rule.target==='@revealed-menu'){
    const [before,after]=frames;
    if(frames.length!==2 || after.action?.type!=='click')return failed('메뉴 열기 경로가 달라졌습니다.');
    const added=after.paint.stops.filter(c=>c.front && !c.hidden && !c.blocked && c.region &&
      !before.paint.stops.some(b=>b.front && b.name===c.name && b.role===c.role));
    const focused=after.paint.focused;
    if(added.filter(c=>['link','menuitem'].includes(c.role)).length<2)return failed('메뉴 영역을 구분하지 못했습니다.');
    const inside=added.some(c=>c.position===focused?.position);
    if(!inside && focused?.region && focused?.name!==after.action.name)return failed('포커스가 어느 메뉴에 있는지 불명확합니다.');
    return checked(!inside,inside?'새 메뉴 안으로 포커스가 이동했습니다.':'새로 열린 메뉴에 포커스가 없습니다.');
  }
  if (rule.kind==='collapsed' && rule.target==='@notice'){
    if (frames.length!==2 || frames[0].notice?.count!==1 || frames[1].action?.sig!=='key:Escape' ||
        !frames[1].notice || frames[1].notice.count>1) return failed('같은 안내창을 확인할 수 없습니다.');
    if(frames[1].notice.count===1 && frames[1].notice.consent!==frames[0].notice.consent)
      return failed('다른 안내 영역이 표시됐습니다.');
    return checked(frames[1].notice.count!==0,frames[1].notice.count?'안내창이 남아 있습니다.':'안내창이 닫혔습니다.');
  }
  if(rule.kind==='focus-bound'){
    const {requested,sequence}=JSON.parse(rule.target);
    if(requested){
      const {name,role,visible}=requested;
      const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}_\p{M}]+/gu,' ').trim();
      if(!name || !norm(name) || !Array.isArray(sequence) || !sequence.length ||
          sequence.some(k=>!['Tab','Shift+Tab'].includes(k)) || frames.length!==sequence.length+1 ||
          frames.slice(1).some((f,i)=>f.action?.sig!=='key:'+sequence[i]) ||
          frames.some(f=>f.boundary.busy || f.modal?.count)) return failed('입력 경로를 재확인할 수 없습니다.');
      const initial=frames[0].paint.stops;
      const candidates=initial.filter(c=>norm(c.name||'')===norm(name));
      const focus=frames.at(-1).paint.focused;
      if(candidates.length>1 || !focus || !focus.name ||
         !initial.some(c=>c.front&&!c.hidden))return failed('포커스 위치나 대상을 구분할 수 없습니다.');
      const matches=norm(focus.name)===norm(name);
      if(!matches && (norm(focus.name).includes(norm(name)) || norm(name).includes(norm(focus.name))))
        return failed('일부만 일치하는 이름을 확인했습니다.');
      const compatible=['card','control'].includes(role) || role===focus.role ||
        (['textbox','input'].includes(role)&&['input','textbox'].includes(focus.role));
      return checked(!matches||!compatible||!!focus.blocked||!!focus.hidden||!!visible&&!focus.front,
        sequence.join(' → ')+' · 요청 '+name+' · 실제 '+focus.name);
    }
  }
  return original.decide(rule,frames);
}

async function observe(page, frame, bytes) {
  frame.notice=await page.evaluate(inspectNotice);
  await original.observe(page,frame,bytes);
  if (frame.modal.count && frame.action) return;
  const layer=await page.evaluate(blockingLayer,!frame.action);
  if (!layer) return;
  frame.modal={count:1,inside:layer.inside};
  if (layer.heading && !frame.surfaces.length) frame.surfaces.push(layer.heading);
}
export const hooks={...original,observe,decide};
export const replay=(url,plan)=>play(url,plan,hooks);
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  main(process.argv[2],hooks).catch(e=>{
    if (process.env.FRAMEPICK_QA_DEBUG==='1') console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 복구 경로를 확인하지 못했습니다.'}));
    process.exitCode=1;
  });
}
