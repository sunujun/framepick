// Passive observations only. Use the guarded discovery runtime for every input and replay.
import jpeg from 'jpeg-js';
import {pathToFileURL} from 'node:url';
import {main, decision, replay as play} from './discovery.mjs';

function inspectPaint(){
  const clean=s=>(s||'').replace(/\s+/g,' ').trim().slice(0,72);
  const name=e=>clean(e.getAttribute('aria-label') ||
    e.getAttribute('aria-labelledby')?.split(' ').map(k=>document.getElementById(k)?.textContent).join(' ')||
    e.labels?.[0]?.textContent||e.innerText||e.title||e.getAttribute('placeholder')||e.querySelector('img')?.alt);
  const active=document.activeElement;
  const modal='dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]';
  const top=active?.closest(modal);
  const nodes=[...document.querySelectorAll('button,summary,textarea,input,select,a[href],[tabindex],[contenteditable=true]')];
  const clip=(x,y,r,b)=>[Math.max(x,0),Math.max(y,0),Math.min(r,innerWidth),Math.min(b,innerHeight)];
  const collapsed=[...document.querySelectorAll('[aria-expanded=false][aria-controls]')].slice(0,100)
    .flatMap(el=>el.getAttribute('aria-controls').split(/\s+/).map(id=>document.getElementById(id))).filter(Boolean);
  const stops=[];
  for(const el of nodes.slice(0,500)){
    if(el!==active && (el.tabIndex<0||el.matches(':disabled')||el.closest('[inert],[hidden]')))continue;
    const b=el.getBoundingClientRect();
    const [x,y,r,d]=clip(b.left,b.top,b.right,b.bottom);
    const drawn=b.width>1&&b.height>1 && el.checkVisibility({opacityProperty:true,visibilityProperty:true});
    if(!drawn && el!==active && !(b.width>1&&b.height>1))continue;
    const front=drawn&&r-x>1&&d-y>1&&el.contains(document.elementFromPoint((x+r)/2,(y+d)/2));
    const hidden=!!el.closest('[aria-hidden=true],[inert],[hidden]');
    const role=el.getAttribute('role')||({BUTTON:'button',SUMMARY:'button',A:'link',INPUT:'input'})[el.tagName]||'other';
    const container=el.closest('nav,[role=navigation],[role=menu],aside,details');
    const blocked=hidden||collapsed.some(root=>root.contains(el))||
      !!(container && !front && (!drawn||r<=0||x>=innerWidth));
    const landmark=el.closest('header,footer,main,nav,aside,section,article,[role=navigation],[role=contentinfo]');
    const area=clean([el.closest('header,footer,main')?.tagName,landmark?.getAttribute('aria-label')||
      landmark?.querySelector('h1,h2,h3')?.innerText||landmark?.tagName].filter(Boolean).join(' '));
    const hint=clean([el.getAttribute('aria-description'),el.title,el.getAttribute('aria-keyshortcuts')]
      .filter(Boolean).join(' '));
    // Emit a feature bit, never the destination URL or id.
    const fragment=el.tagName==='A'&&el.getAttribute('href')?.startsWith('#')&&el.hash.slice(1);
    const dest=fragment&&document.getElementById(fragment);
    const jumpLabel=/\b(?:skip|jump|go)\b.{0,30}\b(?:content|main)\b|본문.{0,10}(?:이동|바로|건너)/i.test(name(el));
    const region=dest?.nodeType===1 && !dest.closest('header,nav,footer,[role=navigation]') &&
      dest.checkVisibility({visibilityProperty:true}) && (dest.compareDocumentPosition(el)&Node.DOCUMENT_POSITION_PRECEDING);
    const mainJump=!!(region && (dest.matches('main,[role=main]') ||
      dest.querySelector('main,[role=main]') || /^(main|content)([-_]?content)?$/i.test(fragment) ||
      (jumpLabel && (dest.matches('section,article,[role=region]') || dest.querySelector('h1,h2,[role=heading]')))));
    stops.push({mainJump,blocked,hint,area,side:!!el.closest('aside,[role=complementary]'),position:nodes.indexOf(el),name:name(el),role,front,hidden,active:el===active,inScope:!top||top.contains(el),
      region:!!el.closest(modal+',nav,[role=navigation],[role=menu],aside,[popover],details'),
      disclosure:el.getAttribute('aria-expanded'),order:el.tabIndex,box:front?[x,y,r,d].map(Math.round):null});
  }
  stops.sort((a,b)=>(a.order||1e7)-(b.order||1e7));
  const focus=stops.find(c=>c.active);
  return {stops:stops.slice(0,150), focused:focus||null};
}

// Store only a low-resolution luminance grid in the Node process. Never send pixels to the model.
export async function observe(page,frame,bytes){
  const {width,height,data}=jpeg.decode(bytes,{useTArray:true,maxResolutionInMP:8});
  const stride=4, grid=new Uint8Array(Math.ceil(width/stride)*Math.ceil(height/stride));
  let i=0;
  for(let y=0;y<height;y+=stride)for(let x=0;x<width;x+=stride){
    const j=4*(y*width+x);
    grid[i++]=(data[j]*3+data[j+1]*6+data[j+2])/10;
  }
  Object.defineProperty(frame,'pixels',{value:{width,height,stride,grid}});
  frame.paint=await page.evaluate(inspectPaint);
  // Context only: never use descriptions to authorize actions or change replay identity.
  for(const control of frame.controls){
    const help=frame.paint.stops.filter(s=>s.name===control.name&&s.role===control.role&&s.hint);
    if(help.length===1)control.zone=[control.zone,help[0].hint].filter(Boolean).join(' · ').slice(0,88);
  }
}

function compareRegion(start,open,end,boxes){
  if(!start||!open||!end||[open,end].some(p=>p.width!==start.width||p.height!==start.height))return null;
  const {stride,width}=start;
  let changed=0, retained=0, reverted=0;
  const samples=new Set();
  for(const [x,y,r,b] of boxes){
    for(let j=y;j<b;j+=stride)for(let i=x;i<r;i+=stride){
      const k=Math.floor(j/stride)*Math.ceil(width/stride)+Math.floor(i/stride);
      if(samples.has(k))continue;
      samples.add(k);
      const delta=Math.abs(open.grid[k]-start.grid[k]);
      if(delta<30)continue;
      changed++;
      if(Math.abs(open.grid[k]-end.grid[k])<delta*.4)retained++;
      if(Math.abs(start.grid[k]-end.grid[k])<delta*.4)reverted++;
    }
  }
  if(changed<12)return null;
  return {samples:changed,retained:Math.round(100*retained/changed),reverted:Math.round(100*reverted/changed)};
}

const shown=f=>(f.paint?.stops||[]).filter(c=>c.front&&c.name);
const same=(a,b)=>a.role===b.role&&a.name===b.name &&
  a.box.every((v,i)=>Math.abs(v-b.box[i])<12);

function surface(frames){
  const end=frames.at(-1),open=frames.at(-2),start=frames[end.originFrame??0];
  if(!start||start===open||start===end)return null;
  const old=shown(start),now=shown(end);
  const added=shown(open).filter(c=>!old.some(a=>same(a,c)));
  const region=added.filter(c=>c.region);
  const candidates=(region.length?region:added.filter(c=>c.role==='link')).slice(0,16);
  if(!candidates.length||(!region.length&&candidates.length<2))return null;
  const pixels=compareRegion(start.pixels,open.pixels,end.pixels,candidates.map(c=>c.box));
  if(!pixels)return null;
  const remaining=candidates.filter(c=>now.some(a=>same(a,c))).length;
  const stuck=remaining/candidates.length>=.6, closed=remaining===0;
  const consistent=stuck&&pixels.retained>=65 || closed&&pixels.reverted>=55;
  const conflict=stuck&&pixels.reverted>=65 || closed&&pixels.retained>=70;
  if(!consistent&&!conflict)return null;
  return {stuck,status:conflict?'conflict':'confirmed',...pixels,
    reason:'새로 나타난 조작 요소 '+candidates.length+'개 중 '+remaining+'개 유지 · '+
      (pixels.retained>pixels.reverted?'열린 화면과 '+pixels.retained:'처음 화면과 '+pixels.reverted)+'% 일치'};
}

export function crossCheck(rule,frames){
  const last=frames.at(-1),prev=frames.at(-2);
  let base=decision(rule,frames);
  const unknown={status:'insufficient',reason:'비교할 화면 근거가 부족합니다.'};
  if(!prev||!last.paint)return {...base,visual:unknown};
  let visual=unknown;
  if(rule.kind==='collapsed'||rule.kind==='focus-return'){
    visual=surface(frames)||unknown;
    if(visual.status==='conflict')return {visual,defect:null,reason:'화면 변화와 조작 가능한 요소의 상태가 서로 다릅니다.'};
    if(visual.status==='confirmed'){
      if(rule.kind==='collapsed' || last.hasTrigger){
        const focus=rule.kind==='focus-return';
        const missing=focus&&!last.returned;
        base={defect:visual.stuck||missing,reason:(visual.stuck?'메뉴·창이 남아 있습니다.':'메뉴·창이 닫혔습니다.')+
          (focus?(missing?' 포커스 복귀 실패':' 포커스 복귀 확인'):'')};
      }
    }
  }
  const focus=last.paint.focused;
  if(rule.kind==='wrap-links'){
    // Reconstruct the boundary on each build. Hidden background links never define it.
    const initial=shown(frames[last.originFrame??0]);
    const links=shown(prev).filter(c=>['link','menuitem'].includes(c.role)&&
      c.inScope&&!c.hidden&&!initial.some(a=>a.name===c.name&&a.role===c.role));
    const reverse=last.action?.name==='Shift+Tab';
    if(!['Shift+Tab','Tab'].includes(last.action?.name)||links.length<2||
       !links.at(reverse?0:-1).active){
      return {visual:unknown,defect:null,reason:'메뉴 안의 시작 링크를 확정하지 못했습니다.'};
    }
    const expected=links.at(reverse?-1:0);
    const matches=shown(last).filter(c=>same(c,expected));
    if(matches.length>1)return {visual:unknown,defect:null,reason:'같은 위치에 여러 링크가 있습니다.'};
    base={defect:!matches[0]?.active,reason:'메뉴 안에서 순환 · 기대 '+expected.name+' · 실제 '+(last.focus||'문서 본문')};
  }
  if(rule.kind==='focus-bound'){
    // Rebind on *each* build. A matching accessible name alone cannot prove identity.
    const {name,role,area,visible,avoid,side}=JSON.parse(rule.target);
    const identity=c=>c.name===name && c.role===role && c.area===area && (!side||c.side) && !c.hidden && !c.blocked;
    const candidates=frames[0].paint.stops.filter(identity);
    if(!name||candidates.length!==1||!['Tab','Shift+Tab'].includes(last.action?.name)){
      return {visual:unknown,defect:null,reason:'키보드 대상이나 시작 영역을 확인할 수 없습니다.'};
    }
    const crossed=avoid && frames.slice(1).find(f=>f.paint?.focused?.blocked);
    const matched=!!focus && identity(focus) && focus.position===candidates[0].position;
    const shown=!!focus?.front&&!focus?.hidden;
    const problem=!!crossed || !matched || (visible&&!shown);
    const note=crossed?'닫힌 영역을 거쳐 이동했습니다. ':matched&&visible&&!shown?'포커스가 가려졌습니다. ':'';
    return {defect:problem, reason:note+(frames.length-1)+'회 입력 · 기대 '+name+' · 실제 '+(last.focus||'문서 본문'),
      visual:{status:focus?'confirmed':'insufficient',reason:shown?'현재 포커스 위치가 보입니다.':'포커스 위치가 화면에 보이지 않습니다.'}};
  }
  if(rule.kind==='focus-order'){
    if(!last.action||!['Tab','Shift+Tab'].includes(last.action.name)){
      return {visual:unknown,defect:null,reason:'키보드 이동 순서를 확인할 수 없습니다.'};
    }
    const jump=rule.target==='@main';
    const label=jump?'본문 바로가기':rule.target;
    const matches=jump?focus?.mainJump:decision({...rule,kind:'focus'},frames).defect===false;
    const visible=!!focus?.front&&!focus.hidden;
    return {defect:!(visible&&matches),reason:(frames.length-1)+'번째 키 입력 · 기대 '+label+' · 실제 '+(last.focus||'문서 본문'),
      visual:{status:focus?'confirmed':'insufficient',reason:visible?'현재 포커스 위치가 보입니다.':'화면에서 포커스된 요소를 확인하지 못했습니다.'}};
  }
  if(rule.kind==='focus-path'){
    const blocked=frames.slice(1).find(f=>f.paint?.focused?.blocked);
    if(blocked)return {defect:true,reason:'닫힌 영역에서 포커스가 멈췄습니다.',
      visual:{status:'confirmed',reason:'가려진 영역으로 이동 · '+(blocked.focus||'이름 없는 요소')}};
    base=decision({...rule,kind:'focus'},frames);
  }
  if(rule.kind==='wrap-forward'){
    const items=prev.paint.stops.filter(c=>c.front&&c.inScope&&!c.hidden&&c.order>=0);
    if(items.length<2||!items.at(-1).active||!items[0].name)
      return {visual:unknown,defect:null,reason:'마지막 항목에서 시작한 순환 이동인지 확인할 수 없습니다.'};
    const first=items[0];
    const now=last.paint.stops.find(c=>c.front&&c.inScope&&!c.hidden&&c.order>=0);
    base={defect:!now?.active||now.name!==first.name||now.role!==first.role,reason:'첫 항목으로 순환 · 기대 '+first.name+' · 실제 '+(last.focus||'문서 본문')};
  }
  if(rule.kind==='focus-visible'){
    if(!focus&&!last.focus)return {visual:unknown,defect:null,reason:'포커스를 찾지 못했습니다.'};
    base={defect:!focus?.front||focus.hidden,reason:'키보드 포커스 · '+(last.focus||'문서 본문')};
  }
  if(['wrap','wrap-links','focus-path','wrap-forward','focus','focus-inside','focus-visible','focus-move','cancel-focus'].includes(rule.kind)){
    if(focus){
      const visible=focus.front&&!focus.hidden;
      visual={status:'confirmed',reason:visible?'포커스가 화면에서 조작 가능한 요소에 있습니다.':'포커스가 가려지거나 숨겨진 요소에 있습니다.'};
      if(!visible&&base.defect===false){
        // Reaching a named control and its on-screen visibility are different assertions.
        visual={status:'insufficient',reason:'포커스 위치는 확인했지만 화면에 가린 요소가 있습니다.'};
      }
    } else if(!last.focus && base.defect===true && prev.paint?.focused){
      visual={status:'confirmed',reason:'직전 요소에서 포커스가 빠져 문서 본문으로 이동했습니다.'};
    }
  }
  return {...base,visual};
}

const hooks={observe,decide:crossCheck};
export const replay=(url,plan)=>play(url,plan,hooks);
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main(process.argv[2],hooks).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저 화면을 교차 검증하지 못했습니다.'}));
    process.exitCode=1;
  });
}
