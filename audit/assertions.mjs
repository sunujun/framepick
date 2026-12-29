// Evaluate the user's predicate on the actual trace, both live and on replay.
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {main, replay as play, sig, selector} from './discovery.mjs';
import {hooks as scoped,bind} from './scoped.mjs';
import {decide as fallback} from './roving.mjs';

export const CONTRACT_VERSION = 2;
const supported=c=>c?.version===1||c?.version===CONTRACT_VERSION;
const norm=s=>(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu,' ').trim();
const pending=reason=>({defect:null,reason,visual:{status:'insufficient',reason}});
const checked=(ok,reason)=>({defect:!ok,reason,visual:{status:'confirmed',reason}});

// Active surface membership is observed independently of the requested result.
// Only booleans and field types cross the boundary. Never read field values.
function membership({positions,modal,selector,trigger}){
  const nodes=document.querySelectorAll('button,summary,textarea,input,select,a[href],[tabindex],[contenteditable=true]');
  const shown=e=>{
    if(!e?.checkVisibility({visibilityProperty:true,opacityProperty:true})||e.closest('[inert],[aria-hidden=true],[hidden]'))return false;
    const b=e.getBoundingClientRect();
    const x=(Math.max(0,b.left)+Math.min(innerWidth,b.right))/2;
    const y=(Math.max(0,b.top)+Math.min(innerHeight,b.bottom))/2;
    return b.height>1 && b.width>1 && e.contains(document.elementFromPoint(x,y));
  };
  const semantic=[...document.querySelectorAll('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true],:popover-open')].filter(shown);
  let root=semantic.length===1?semantic[0]:null;
  if(!root && modal===1 && !semantic.length){
    for(let el=document.elementFromPoint(innerWidth/2,innerHeight/2);el && el!==document.body;el=el.parentElement){
      if(el.matches('header,footer,nav,main,[role=navigation]'))continue;
      const b=el.getBoundingClientRect();
      if(['fixed','absolute'].includes(getComputedStyle(el).position) && b.height>innerHeight*.25 &&
         b.width>innerWidth*.25 && el.querySelector('button,input,select,textarea,[role=button]')){root=el;break}
    }
  }
  const groupSelector='[role=group],[role=radiogroup],fieldset,[role=listbox],[role=toolbar]';
  const groups=[...document.querySelectorAll(groupSelector)];
  const group=e=>groups.indexOf(e?.closest(groupSelector));
  const label=e=>(e?.getAttribute('aria-label') ||
    e?.getAttribute('aria-labelledby')?.split(/\s+/).map(id=>document.getElementById(id)?.textContent).join(' ') ||
    e?.labels?.[0]?.innerText || e?.getAttribute('placeholder') || e?.title || '').trim().slice(0,72);
  const heading=label(root)||root?.querySelector('h1,h2,h3,h4,[role=heading]')?.innerText?.trim().slice(0,72)||'';
  const choices=root && [...root.querySelectorAll('select,[role=option],[role=radio],input[type=radio],input[type=checkbox],label,[onclick]')]
    .slice(0,200).filter(shown);
  const option=e=>e.matches('[role=option],[role=radio],input[type=radio],input[type=checkbox]') ||
    (e.localName==='label'&&e.control?.matches('input[type=radio],input[type=checkbox]')) ||
    (e.hasAttribute('onclick') && !e.matches('a,button,[role=button]') &&
     /(?:option|choice|variant|plan)/i.test(e.className));
  const grouped=!!choices?.some(e=>e.matches('select') && e.options.length>=2 ||
    option(e)&&choices.some(p=>p!==e && option(p) && p.parentElement===e.parentElement && p.localName===e.localName));
  const controls=document.querySelectorAll(selector);
  if(!trigger)globalThis.__framepickOpeners=controls;
  const opener=trigger && globalThis.__framepickOpeners?.[trigger.index];
  const panels=(opener?.getAttribute('aria-controls')||opener?.getAttribute('aria-owns')||'')
    .split(/\s+/).filter(Boolean).map(id=>document.getElementById(id)).filter(Boolean);
  function menuRoot(e){
    for(let x=e.parentElement;x && x!==document.body;x=x.parentElement){
      if(x.matches('nav,[role=navigation],[role=menu],details,[role=menubar]') ||
        /(?:^|[-_\s])(?:menu|navigation|nav|drawer|dropdown)(?:$|[-_\s])/i.test(x.className))return x;
    }
    return null;
  }
  // Controls visible but absent from the Tab order can still satisfy a reveal test.
  const fields=[...document.querySelectorAll('input,textarea,[role=textbox],[role=searchbox]')].slice(0,200)
    .filter(shown).map(e=>({role:e.getAttribute('role')||'input',name:label(e),front:true,
      membership:{dialog:!!root?.contains(e),type:e.type||'',nav:!!menuRoot(e)}}));
  const entries=positions.map(i=>{
    const e=nodes[i];
    if(!e)return null;
    return {dialog:!!root?.contains(e),type:e.matches('input,textarea')?e.type:'',
      group:group(e),controlled:panels.some(p=>p.contains(e)),inMenu:!!menuRoot(e),
      card:/(?:^|[-_\s])(?:card|tile)(?:$|[-_\s])/i.test(e.className)||!!e.querySelector('h1,h2,h3,h4,[role=heading]'),
      titles:[...e.querySelectorAll('h1,h2,h3,h4,[role=heading],strong,[class*=title]')].slice(0,8)
        .filter(shown).map(el=>el.innerText?.trim().slice(0,72)),
      heading:!!e.querySelector('h1,h2,h3,h4,[role=heading]'),nav:!!e.closest('nav,[role=navigation],[role=menu],details,[role=menubar]'),
      active:e===document.activeElement};
  });
  return {entries,grouped,heading,fields,hasPanel:panels.length>0,
    expanded:opener?.getAttribute('aria-expanded'),group:group(opener),layer:!!root,ambiguous:semantic.length>1,
    body:document.activeElement===document.body,ready:document.readyState==='complete'};
}

// A disclosure link can change its fragment when the bug is fixed. For an
// explicit, single opener only, pin its unique role/name/owner/ancestry instead.
// Actual navigation tasks continue to require the full scoped URL binding.
async function linkBindings(page,controls){
  const indices=controls.filter(c=>c.role==='link').map(c=>c.index);
  if(!indices.length)return;
  const routes=await page.evaluate(({selector,indices})=>{
    const all=document.querySelectorAll(selector);
    return Object.fromEntries(indices.map(i=>{
      const e=all[i];
      return [i,e?.origin===location.origin?e.pathname+e.search:null];
    }));
  },{selector,indices});
  const seen=new Map();
  for(const c of controls){
    if(!routes[c.index]||c.role!=='link'||!c.binding||!c.scope||c.scope.ambiguous)continue;
    const key=createHash('sha256').update(JSON.stringify(['disclosure',routes[c.index],c.role,norm(c.name),
      c.scope.tree.map(([k,n])=>[k,norm(n)]),norm(c.scope.owner)])).digest('hex');
    if(!seen.has(key))seen.set(key,[]);
    seen.get(key).push(c);
  }
  for(const [key,items] of seen){
    if(items.length===1)items[0].binding=key;
  }
}

// For repeated buttons only an unambiguous neighbouring label is useful.
// A shared verb prefix may be removed only on explicitly disclosed popups.
async function controlLabels(page,controls){
  const buttons=controls.filter(c=>c.role==='button');
  const fields=await page.evaluate(({selector,indices})=>{
    const nodes=document.querySelectorAll(selector);
    return indices.map(i=>{
      const button=nodes[i];
      if(!button)return '';
      for(let p=button.parentElement,depth=0;p && depth<3 && p!==document.body;p=p.parentElement,depth++){
        if(p.querySelectorAll('button,[role=button]').length!==1)break;
        const fields=p.querySelectorAll('input,select,textarea');
        const labels=p.querySelectorAll('label,legend');
        if(fields.length===1 && labels.length===1 && (!labels[0].control||labels[0].control===fields[0]) &&
          labels[0].checkVisibility({visibilityProperty:true,opacityProperty:true}))
          return labels[0].innerText?.trim().slice(0,72)||'';
      }
      return '';
    });
  },{selector,indices:buttons.map(c=>c.index)});
  const labels=new Map();
  for(const [i,c] of buttons.entries()){
    if(!c.scope||c.scope.ambiguous)continue;
    const stripped=norm(c.name).replace(/^(?:open|show|expand|abrir|ouvrir|öffnen|apri|열기)\s+/u,'');
    if(c.popup && stripped!==norm(c.name) && stripped.split(' ').length>=2)c.disclosure=stripped;
    if(fields[i]){
      c.field=fields[i];
      c.scope.heading=fields[i];
    }
    if(!c.field)continue;
    const key=createHash('sha256').update(JSON.stringify(['field-button',c.role,c.disclosure||norm(c.name),
      norm(c.field),c.scope.tree.map(([k,n])=>[k,norm(n)]),norm(c.scope.owner)])).digest('hex');
    if(!labels.has(key))labels.set(key,[]);
    labels.get(key).push(c);
  }
  for(const [key,items] of labels)if(items.length===1)items[0].binding=key;
}

async function identify(page,frame){
  await scoped.identify(page,frame);
  await linkBindings(page,frame.controls);
  await controlLabels(page,frame.controls);
}
function rebind(controls,signature,anchor){
  const [role,name]=JSON.parse(signature);
  if(role==='button'){
    const special=controls.filter(c=>anchor&&c.binding===anchor&&c.role===role&&(c.field||c.disclosure));
    if(special.length===1)return sig(special[0]);
    const changed=controls.filter(c=>c.role==='button' && c.disclosure && c.disclosure===norm(name));
    if(anchor && changed.length===1 && !controls.some(c=>c.role===role&&norm(c.name)===norm(name))){
      const alias={...changed[0], name};
      bind([alias]);
      if(alias.binding===anchor)return sig(changed[0]);
    }
  }
  if(role!=='link')return scoped.rebind(controls,signature,anchor);
  const hits=controls.filter(c=>anchor && c.binding===anchor && c.role===role && norm(c.name)===norm(name));
  if(hits.length!==1)throw Error('missing or ambiguous disclosure link');
  return sig(hits[0]);
}

async function observe(page,frame,bytes){
  await scoped.observe(page,frame,bytes);
  await linkBindings(page,frame.controls);
  await controlLabels(page,frame.controls);
  const stops=frame.paint.stops;
  const trigger=frame.action && frame.action.type==='click'?frame.action.sig:null;
  if(!frame.action){
    page.__framepickOpeners=new Map(frame.controls.map(c=>[sig(c),{index:c.index}]));
    page.__framepickOpener=null;
  }else if(trigger)page.__framepickOpener=page.__framepickOpeners?.get(trigger);
  const {entries,...context}=await page.evaluate(membership,{positions:stops.map(c=>c.position),
    selector,trigger:page.__framepickOpener||null,modal:frame.modal.count});
  for(const [i,c] of stops.entries())c.membership=entries[i];
  const current=stops.find(c=>c.position===frame.paint.focused?.position);
  if(current)frame.paint.focused.membership=current.membership;
  frame.assertion=context;
}

function region(c,where){
  if(!where)return true;
  const kinds=c.scope?.tree?.map(([kind])=>kind)||[];
  if(where==='menu'||where==='nav')return c.membership?.controlled || c.membership?.inMenu || c.membership?.nav || !!c.scope?.owner || kinds.some(k=>k==='nav'||k==='menu');
  if(where==='dialog')return c.membership?.dialog;
  if(where==='group')return c.membership?.group>=0;
  if(where==='panel')return !!(c.membership?.controlled||c.membership?.dialog||c.membership?.inMenu||c.scope?.owner);
  return kinds.includes(where);
}
function role(c,want){
  if(['field','input','textbox'].includes(want))return (['input','textbox','searchbox','combobox'].includes(c.role) || c.membership?.type==='textarea') &&
      !/^(checkbox|radio|hidden|submit|button|image|reset|file|range|color)$/.test(c.membership?.type);
  if(want==='menu item')return ['menuitem','link','button'].includes(c.role);
  if(want==='output')return !['link','button','menuitem','tab','checkbox','radio'].includes(c.role);
  if(want==='card')return !!c.scope?.heading || !!c.membership?.card || !!c.membership?.heading;
  if(want==='checkbox'||want==='radio button')return [c.role,c.membership?.type].includes(want.split(' ')[0]);
  return want==='control'||c.role===want;
}
function named(c,t){
  const name=norm(c.name),want=norm(t.name);
  if(!want)return false;
  if(name===want || (t.role==='card' && (norm(c.scope?.heading)===want ||
       c.membership?.titles?.some(title=>norm(title)===want))))return true;
  if(['field','input','textbox'].includes(t.role)){
    const kind=({email:'email','e mail':'email','이메일':'email',phone:'tel',telephone:'tel',password:'password',search:'search',검색:'search'})[want];
    if(kind && (c.membership?.type===kind || (' '+name+' ').includes(' '+want+' ')))return true;
  }
  return false;
}
const visible=c=>c.front&&!c.hidden&&!c.blocked&&!c.scope?.ambiguous;
const shown=(f,t)=>f.paint.stops.filter(c=>visible(c)&&region(c,t.region)&&role(c,t.role));
const active=f=>f.assertion.layer || f.modal.count===1;
const menu=f=>f.paint.stops.filter(c=>visible(c)&&(!f.assertion.hasPanel||c.membership?.controlled)&&region(c,'menu')&&['link','menuitem','button'].includes(c.role));
const has=(items,c)=>items.some(p=>p.role===c.role&&norm(c.name)===norm(p.name));
const appeared=(start,f)=>menu(f).filter(c=>!has(menu(start),c));
const nav=where=>['menu','nav'].includes(where);

function reveal(t,before,last){
  if(t.region==='dialog'){
    if(active(before))return pending('클릭 전에 열린 창이 있습니다.');
    if(!active(last))return checked(false,'요청한 대화상자가 열리지 않았습니다.');
    if(t.title){
      const heading=norm(last.assertion.heading);
      if(!heading||!(' '+heading+' ').includes(' '+norm(t.title)+' '))return pending('요청한 창의 제목과 화면을 대조할 수 없습니다.');
    }
    if(!t.role)return checked(true,'클릭 후 대화상자가 열렸습니다.');
    if(!last.assertion.layer)return pending('열린 창과 내부 항목의 소속이 불명확합니다.');
    if(t.role==='choices')return last.assertion.grouped?checked(true,'열린 대화상자 안에서 선택지 묶음을 확인했습니다.'):
      pending('대화상자에 표시된 선택지 묶음을 확인하지 못했습니다.');
  }
  if(!t.role && nav(t.region)){
    const changed=appeared(before,last);
    return checked(changed.length>0,'새로 표시된 메뉴 항목 '+changed.length+'개');
  }
  const matches=f=>{
    const items=['input','field','textbox'].includes(t.role) && f.assertion.fields ?
      f.assertion.fields.filter(c=>role(c,t.role)&&region(c,t.region)) : shown(f,t);
    return items.filter(c=>named(c,t)&&(!nav(t.region)||!f.assertion.hasPanel||c.membership?.controlled));
  };
  if(matches(before).length)return pending('요청한 항목이 조작 전부터 표시되어 있습니다.');
  const found=matches(last);
  if(found.length>1)return pending('같은 영역에서 대상이 중복됩니다.');
  if(!found.length && last.paint.stops.some(c=>visible(c)&&named(c,t)&&!region(c,t.region)) &&
     !['dialog','menu','nav'].includes(t.region))return pending('표시된 항목의 영역을 확인할 수 없습니다.');
  return checked(found.length===1,(t.region==='dialog'?'대화상자 안 · ':'')+t.name+
    (found.length?' 표시 확인':' 항목이 나타나지 않았습니다.'));
}

function focus(t,frames,opener){
  const first=frames[0],last=frames.at(-1),actual=last.paint.focused;
  if(opener && t.region==='dialog' && (active(first)||!active(frames[1])))
    return pending('포커스를 검사할 창의 열림을 확인하지 못했습니다.');
  if(opener && nav(t.region) && !appeared(first,frames[1]).length && frames[1].assertion.expanded!=='true' && !active(frames[1]))
    return pending('포커스를 검사할 메뉴가 열린 상태인지 불분명합니다.');
  if(!opener && active(first) && t.region!=='dialog')return pending('이미 열린 창이 이동 경로에 있습니다.');
  if(!actual && !last.assertion.body)return pending('현재 포커스를 식별하지 못했습니다.');
  if(actual && (!actual.membership?.active || actual.scope?.ambiguous))return pending('포커스 위치가 관찰 중 바뀌었습니다.');
  if(t.region==='group' && !(last.assertion.group>=0))return pending('조작한 항목의 소속 그룹을 확인하지 못했습니다.');
  const label=c=>named(c,t)&&role(c,t.role)&&
    (t.region!=='group'||c.membership?.group===last.assertion.group)&&
    (!nav(t.region)||!last.assertion.hasPanel||c.membership?.controlled);
  let candidates=last.paint.stops.filter(c=>label(c)&&region(c,t.region)&&!c.hidden&&!c.blocked);
  if(t.visible || opener)candidates=candidates.filter(visible);
  if(candidates.length>1)return pending('같은 역할과 이름을 가진 목적지가 여러 곳에 있습니다.');
  if(!candidates.length){
    if(actual && label(actual) && !region(actual,t.region))return pending('포커스 대상의 소속 영역을 확인하지 못했습니다.');
    const overlaps=last.paint.stops.some(c=>visible(c)&&role(c,t.role)&&region(c,t.region)&&
      norm(c.name)!==norm(t.name)&&(' '+norm(c.name)+' ').includes(' '+norm(t.name)+' '));
    if(overlaps && (!actual || norm(actual.name).includes(norm(t.name))))return pending('목적지 이름이 일부만 일치합니다.');
    if(!first.paint.stops.some(visible) || (last.paint.stops.length>=150 && !actual?.front))return pending('목적지 목록이 불완전합니다.');
  }
  let edge=true;
  if(t.edge){
    const ordered=shown(frames[1],t).filter(c=>!has(shown(first,t),c));
    if(!ordered.length)return pending('요청한 순서의 항목을 찾을 수 없습니다.');
    edge=label(t.edge==='first'?ordered[0]:ordered.at(-1));
  }
  const ok=!!actual && edge && candidates[0]?.position===actual.position && !actual.hidden && !actual.blocked &&
      (!t.visible||actual.front);
  return checked(ok,'기대 '+t.name+' ('+t.role+') · 실제 '+(actual?.name||last.focus||'본문')+(edge?'':' · 항목 순서 불일치'));
}

function close(t,frames){
  const [initial,opened]=frames,prior=frames.at(-2),last=frames.at(-1);
  const returning=t.test==='return';
  if(returning && !last.hasTrigger)return pending('창을 연 요소를 확인하지 못했습니다.');
  let closed;
  if(t.region==='dialog'){
    if(active(initial)||!active(opened)||!active(prior))return pending('Escape 직전 열린 대화상자를 확인하지 못했습니다.');
    closed=!active(last);
  }else{
    const added=appeared(initial,opened).filter(c=>c.role!=='button'&&has(menu(prior),c));
    const expanded=opened.assertion.expanded==='true' && prior.assertion.expanded==='true';
    if(!added.length && !expanded){
      const modalMenu=!active(initial)&&active(opened)&&active(prior);
      if(modalMenu)return checked(!active(last)&&(!returning||last.returned),
        (active(last)?'메뉴 창이 남아 있습니다.':'메뉴 창이 닫혔습니다.')+(returning?(last.returned?' 포커스 복귀 확인':' 포커스 복귀 실패'):''));
      const priorCheck=scoped.decide({kind:returning?'focus-return':'collapsed',target:''},frames);
      return priorCheck.visual?.status==='confirmed'?priorCheck:pending('Escape 직전 열린 메뉴를 확인하지 못했습니다.');
    }
    const remains=added.filter(c=>has(menu(last),c));
    if(added.length && remains.length && remains.length!==added.length)return pending('일부 메뉴 항목만 사라졌습니다.');
    closed=(!expanded||last.assertion.expanded!=='true')&&!remains.length;
  }
  const reason=(closed?'닫힘 확인':'열린 상태 유지')+(returning?(last.returned?' · 포커스 복귀 확인':' · 포커스 복귀 실패'):'');
  return checked(closed&&(!returning||last.returned),reason);
}

export function decide(rule,frames){
  const contract=rule.target?.startsWith('{')?JSON.parse(rule.target):null;
  if(contract?.version && !supported(contract))return pending('지원하지 않는 검증 조건 버전입니다.');
  if(!supported(contract))return fallback(rule,frames);
  const {opener,keys,expect:t}=contract;
  const start=frames[0],last=frames.at(-1);
  const kind={focus:'focus-bound',reveal:'expanded',close:'collapsed',return:'focus-return'}[t.test];
  if(!kind||kind!==rule.kind || frames.length!==1+Number(!!opener)+keys.length || frames.length<2 ||
     frames.some(f=>f.boundary.busy||!f.assertion?.ready||f.assertion.ambiguous||f.modal.count>1))
    return pending('검증 조건과 관찰 가능한 화면 상태를 확인할 수 없습니다.');
  if(opener){
    const action=frames[1].action;
    const control=start.controls.find(c=>sig(c)===action?.sig);
    if(action?.type!=='click'||!control?.binding||control.scope.ambiguous||
        (opener.role && control.role!==opener.role)||
        (opener.field && (norm(opener.field)!==norm(control.field) || opener.first&&control.order!==1)) ||
        (norm(opener.name)!==norm(control.disclosure) && norm(opener.name)!==norm(control.name) && norm(opener.name)!==norm(control.scope.heading) &&
         (opener.role || norm(opener.name).replace(/ (dialog|modal|popup|대화상자|모달)$/,'')!==norm(control.name)) && !(opener.menu && control.role==='button' &&
         /^(?:(open|show|toggle|expand|main|mobile|site|primary|the) )*(nav(igation)?|menu)( (menu|toggle|button))?$|^(메뉴|메뉴 열기|메뉴 토글)$/.test(norm(control.name)))) ||
        !(region(control,opener.region) || (opener.region==='header'&&region(control,'nav')&&!region(control,'footer'))))
      return pending('클릭한 요소의 이름이나 역할이 요청과 다릅니다.');
  }
  const rest=frames.slice(opener?2:1);
  if(rest.some((f,i)=>f.action?.sig!=='key:'+keys[i]||f.action?.type!=='press'))
    return pending('누른 키나 순서가 검사 목적과 다릅니다.');
  if(t.checkpoint){
    const prior=frames.at(-2).paint.focused;
    if(!prior || !visible(prior) || norm(prior.name)!==norm(t.checkpoint) || !region(prior,t.region))
      return pending('마지막 키를 누르기 전의 포커스 위치가 요청과 다릅니다.');
  }
  if(t.test==='reveal')return reveal(t,start,last);
  if(t.test==='focus')return focus(t,frames,opener);
  return close(t,frames);
}

export const hooks={...scoped,observe,decide,identify,rebind};
export const replay=(url,plan)=>{
  const contract=plan.rule.target?.startsWith('{')?JSON.parse(plan.rule.target):null;
  return play(url,plan,supported(contract)?hooks:{...scoped,decide:fallback});
};
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main(process.argv[2],hooks).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 검증 조건을 확인하지 못했습니다.'}));
    process.exitCode=1;
  });
}
