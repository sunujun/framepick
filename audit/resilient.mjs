// One browser observation path for exploration and replay. Only the guarded inventory
// can authorize a click. Off-screen passive controls are assertion candidates only.
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {main, replay as play, sig} from './discovery.mjs';
import {hooks as base} from './evidence.mjs';

const digest = data => createHash('sha256').update(JSON.stringify(data)).digest('hex');
function canonical(name,role) {
  let label=name.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
  if(role==='link') label=label.replace(/ all$/,'');
  if(role==='button' && /\b(menu|navigation)\b/.test(label))
    label=label.replace(/^(?:open |toggle |mobile )+/,'');
  if(role==='button' && /^(?:navigation|navigation menu|menu)$/.test(label))return 'menu';
  return label;
}

// A short label may survive a copy edit only if the same on-screen group still
// has at least two other distinct siblings. Never pick a duplicate by ordinal.
export function identifyGroups(controls, info) {
  const named=controls.map(c=>canonical(c.name,c.role));
  for(const [i,c] of controls.entries()){
    const item=info[i];
    if(!item)continue;
    c.scrollable=item.scrollable;
    const peers=controls.flatMap((other,j)=>j!==i && c.role===other.role && c.onScreen===other.onScreen
      && item.parent===info[j]?.parent && named[j]!==named[i] ? [named[j]]:[]);
    const distinct=[...new Set(peers)].sort();
    let anchor=null;
    if(named[i] && distinct.length>=2 && c.onScreen)
      anchor=digest(['siblings',c.role,named[i],item.area,distinct]);
    else if(item.path && c.role==='link' && c.total===1)
      anchor=digest(['destination',c.role,named[i],item.area,item.path]);
    if(anchor)c.anchor=anchor;
    // A destination assertion with an independent content check may repair a
    // misdirected link. Ordinary navigation must keep the destination too.
    if(item.path && c.role==='link'){
      c.destination=digest(['link',item.area,item.path,c.stable||named[i]]);
    }
  }
  for(const field of ['anchor','destination']){
    const keys=controls.map(c=>c[field]);
    for(const c of controls)if(c[field] && keys.indexOf(c[field])!==keys.lastIndexOf(c[field]))delete c[field];
  }
}
export function rebind(controls,value,anchor) {
  const [role,name]=JSON.parse(value);
  const choices=controls.filter(c=>c.role===role && (anchor
    ? c.stable===anchor || c.anchor===anchor || c.destination===anchor
    : role!=="link" && c.total===1 && sig(c)===value));
  if(choices.length!==1)throw Error('missing or ambiguous control');
  const match=choices[0];
  if(match.name!==name && canonical(match.name,role)!==canonical(name,role))
    throw Error('changed control purpose');
  return sig(match);
}
async function identify(page,frame){
  const info=await page.evaluate(indices=>{
    const nodes=document.querySelectorAll('button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])');
    const parents=new Map();
    return indices.map(i=>{
      const e=nodes[i];
      if(!e)return null;
      const p=e.closest('ul,ol,nav,[role=menu],[role=navigation],dialog,[role=dialog]') || e.parentElement;
      if(!parents.has(p))parents.set(p,parents.size);
      const b=e.getBoundingClientRect();
      const area=e.closest('nav,header,main,footer,aside,dialog,[role=navigation],[role=dialog]');
      const path=e.tagName==='A' && e.origin===location.origin ? e.pathname+e.hash:null;
      return {path,parent:parents.get(p),area:area?.getAttribute('role')||area?.tagName||'',
        scrollable:b.right>0 && b.left<innerWidth && b.bottom+scrollY>0 && b.top+scrollY<document.documentElement.scrollHeight
          && e.checkVisibility({visibilityProperty:true,opacityProperty:true})};
    });
  },frame.controls.map(c=>c.index));
  identifyGroups(frame.controls,info);
}

function supplement(initial){
  const rendered=e=>!e.closest('[inert],[hidden],[aria-hidden=true]') &&
    e.checkVisibility({visibilityProperty:true,opacityProperty:true});
  const passive=[];
  if(initial)for(const e of [...document.querySelectorAll('[onclick],a:not([href]),[role=link],[role=button],[tabindex="-1"]')].slice(0,250)){
    if(e.tabIndex>=0 && !e.matches('a:not([href]):not([tabindex])') || !rendered(e) ||
       e.matches(':disabled,[aria-disabled=true]') || e.closest('[contenteditable=true]'))continue;
    const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
    if(b.width<2 || b.height<2 || x<0 || x>=innerWidth || y+scrollY<0 || y+scrollY>=document.documentElement.scrollHeight)continue;
    const front=y>=0 && y<innerHeight;
    if(front && !e.contains(document.elementFromPoint(x,y)))continue;
    const name=(e.getAttribute('aria-label')||e.innerText||e.title||'').trim().replace(/\s+/g,' ').slice(0,72);
    if(!name)continue;
    const region=e.closest('nav,aside,[role=navigation],[role=menu]');
    const landmark=e.closest('header,footer,main,nav,aside,section,article,[role=navigation],[role=contentinfo]');
    const area=[e.closest('header,footer,main')?.tagName,landmark?.getAttribute('aria-label')||
      landmark?.querySelector('h1,h2,h3')?.innerText||landmark?.tagName].filter(Boolean).join(' ').replace(/\s+/g,' ').slice(0,72);
    passive.push({name,area,position:-1-passive.length,role:e.getAttribute('role')||(e.tagName==='A'?'link':'button'),
      region:!!region,side:!!e.closest('aside,[role=complementary]'),front,hidden:false,blocked:false,passive:true});
  }
  // A fixed dialog may be a bottom sheet, with no content under the centre point.
  let sheet=false;
  const focus=document.activeElement;
  for(let p=focus;p && p!==document.body;p=p.parentElement){
    const surface=/\b(?:modal|dialog|popover|overlay|sheet|drawer)\b/i.test(p.className);
    if((getComputedStyle(p).position!=='fixed' && !surface) || !rendered(p) || p.matches('header,nav,[role=navigation]'))continue;
    const b=p.getBoundingClientRect();
    if(b.width<innerWidth*.2 || b.height<innerHeight*.15 || !p.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))continue;
    const close=[...p.querySelectorAll('button,[role=button]')].some(e=>rendered(e)&&
      /^(?:close|cancel|dismiss|닫기|취소|×|✕)(?:\s|$)/i.test((e.getAttribute('aria-label')||e.innerText||'').trim()));
    if(close && p.querySelector('input,textarea,form,[role=textbox]'))sheet=true;
  }
  // Some dialogs lack a role and keep focus on the page. Accept a single
  // visible overlay only when its geometry and live controls agree.
  const containers=[...document.querySelectorAll('[class*="modal" i],[class*="dialog" i],[class*="overlay" i],[class*="drawer" i],[class*="popup" i]')].slice(0,200);
  const overlays=containers.filter(p=>{
    if(!rendered(p) || !/^(fixed|absolute)$/.test(getComputedStyle(p).position))return false;
    const b=p.getBoundingClientRect();
    return b.width>=innerWidth*.20 && b.height>=innerHeight*.16 &&
      p.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)) &&
      [...p.querySelectorAll('button,[role=button],input')].some(c=>rendered(c)&&c.getClientRects().length);
  }).filter((el,_,items)=>!items.some(p=>p!==el && p.contains(el)));
  const heading=overlays[0]?.querySelector('h1,h2,h3,[role=heading]')?.innerText?.trim().slice(0,65);
  return {passive,sheet,overlays:overlays.length,heading,inside:!!overlays[0]?.contains(focus)};
}
async function observe(page,frame,bytes){
  await base.observe(page,frame,bytes);
  await identify(page,frame);
  const extra=await page.evaluate(supplement,!frame.action);
  if(!frame.action)frame.passive=extra.passive;
  if(!frame.modal.count && extra.overlays){
    frame.modal={count:extra.overlays,inside:extra.inside};
    if(extra.heading && frame.surfaces.length===0)frame.surfaces.push(extra.heading);
  }else if(!frame.modal.count && extra.sheet)frame.modal={count:1,inside:true};
}
async function settle(page,action,patience){
  await base.settle(page,action);
  if(patience)await page.waitForTimeout(action?420:690);
}
function unknown(reason){
  return {defect:null,reason,visual:{status:'insufficient',reason}};
}
function verified(failed,reason){
  return {defect:failed,reason,visual:{status:'confirmed',reason}};
}
const matches=(c,t)=>c && c.name===t.name && c.role===t.role && c.area===t.area && !c.hidden && !c.blocked;
export function decide(rule,frames){
  const last=frames.at(-1), prior=frames.at(-2);
  if(!prior)return unknown('검사 시작 위치를 확인할 수 없습니다.');
  if(rule.kind==='collapsed' && frames[0].modal?.count===1 && prior.modal?.count===1 &&
      frames.slice(1).every(f=>f.action?.type==='press') && last.action?.name==='Escape'){
    if(last.modal.count>1)return unknown('여러 창이 겹쳐 있습니다.');
    return verified(last.modal.count!==0,last.modal.count?'기존 대화상자가 남아 있습니다.':'기존 대화상자가 닫혔습니다.');
  }
  if(rule.kind==='focus-inside' && prior.modal?.count===0 && frames.length>=3 &&
     ['Tab','Shift+Tab'].includes(last.action?.name)){
    const initial=frames[0].paint.stops;
    const entries=prior.paint.stops.filter(c=>c.front && c.region && !c.hidden &&
      !initial.some(s=>s.position===c.position && s.name===c.name && s.front));
    const entry=last.paint.focused;
    if(entries.length>=2 && entries.some(e=>e.role==='link' || e.role==='menuitem')){
      const inside=entry && entry.front && !entry.hidden && entries.some(e=>e.position===entry.position &&
        e.role===entry.role && entry.name===e.name);
      return verified(!inside,inside?'열린 메뉴 안에서 포커스가 이동했습니다.':'포커스가 새로 열린 메뉴를 벗어났습니다.');
    }
  }
  if(rule.kind==='focus-inside' && last.action?.type==='click' && last.modal?.count===1)
    return verified(!last.modal.inside,last.modal.inside?'열린 창으로 포커스가 이동했습니다.':'포커스가 창 밖에 있습니다.');
  if(rule.kind==='focus-bound'){
    const target=JSON.parse(rule.target);
    if(target.source && (!matches(prior.paint.focused,target.source) ||
        prior.paint.stops.filter(c=>matches(c,target.source)).length!==1))
      return unknown('마지막 키를 누르기 전 출발 요소가 달라졌습니다.');
    if(target.sequence){
      const keys=frames.slice(1).map(f=>f.action?.name);
      if(JSON.stringify(keys)!==JSON.stringify(target.sequence))return unknown('지정된 입력 순서가 바뀌었습니다.');
      const bound=c=>{
        if(!target.phrase)return matches(c,target);
        if(!c || c.role!==target.role || c.hidden || c.blocked)return false;
        const name=c.name.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}_]+/gu,' ').trim();
        return (' '+name+' ').includes(' '+target.phrase+' ');
      };
      const choices=[...(frames[0].passive||[]),...frames[0].paint.stops].filter(bound);
      if(choices.length!==1)return unknown('키보드 대상을 하나로 특정하지 못했습니다.');
      const focus=last.paint.focused;
      const ok=bound(focus) && (choices[0].passive || focus.position===choices[0].position) &&
        (!target.visible || focus.front)
        && (!target.avoid || !frames.slice(1).some(s=>s.paint.focused?.blocked));
      return verified(!ok,keys.join(' → ')+' · 기대 '+target.name+' · 실제 '+(last.focus||'문서 본문'));
    }
    if(target.passive){
      const available=[...frames[0].passive,...frames[0].paint.stops].filter(c=>matches(c,target));
      if(available.length!==1 || !['Tab','Shift+Tab'].includes(last.action?.name))
        return unknown('키보드 대상을 하나로 특정하지 못했습니다.');
      const f=last.paint.focused;
      const ok=!!matches(f,target) && (!target.visible || f.front)
        && (!target.avoid || !frames.slice(1).some(s=>s.paint.focused?.blocked));
      return verified(!ok,'키보드 이동 · 기대 '+target.name+' · 실제 '+(last.focus||'문서 본문'));
    }
  }
  if(rule.kind==='focus-inside' && prior.modal?.count===1 && last.modal?.count===1 && last.modal.inside &&
      frames.slice(1,-1).some(f=>f.action.type==='press' && !f.modal?.inside))
    return verified(true,'이동 도중 포커스가 열린 창 밖으로 빠져나갔습니다.');
  // A large scroll changes pixels behind the menu. Recheck the controller and
  // all newly revealed menu entries before resolving this specific disagreement.
  const result=base.decide(rule,frames);
  if(result.visual?.status==='conflict' && ['collapsed','focus-return','arrival'].includes(rule.kind)){
    const start=frames[last.originFrame??0];
    const opener=frames[(last.originFrame??0)+1]?.action?.sig;
    const control=f=>f.controls.find(c=>sig(c)===opener && c.total===1);
    if(control(start)?.expanded!=='false' || control(prior)?.expanded!=='true' ||
       control(last)?.expanded!=='false' || prior.modal?.count || last.modal?.count)return result;
    const visible=f=>f.controls.filter(c=>c.onScreen && ['link','menuitem'].includes(c.role)).map(sig);
    const old=visible(start), now=visible(last);
    const added=visible(prior).filter(k=>!old.includes(k));
    if(added.length>=2 && added.every(k=>!now.includes(k)) && (rule.kind!=='arrival' || last.arrived===true)
      && (rule.kind!=='focus-return' || last.hasTrigger)){
      return verified(rule.kind==='focus-return' && !last.returned,'메뉴 버튼이 접혔고 새로 나타난 항목이 모두 사라졌습니다.'+
        (rule.kind==='focus-return'?(last.returned?' 포커스 복귀 확인':' 포커스 복귀 실패'):''));
    }
  }
  return result;
}
export const hooks={...base,identify,observe,decide,settle,rebind};
export const replay=(url,plan)=>play(url,plan,hooks);
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  main(process.argv[2],hooks).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 키보드 이동과 화면 상태를 확인하지 못했습니다.'}));
    process.exitCode=1;
  });
}
