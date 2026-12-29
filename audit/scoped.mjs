// The discovery inventory remains the only source of allowed clicks.
// Rebuild an accessible path on each render. Raw references never leave the page.
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {main, replay as play, selector, sig} from './discovery.mjs';
import {hooks as memory} from './memory.mjs';

function hierarchy({selector,indices,positions}) {
  const clean=s=>(s||'').replace(/\s+/gu,' ').trim().slice(0,72);
  const labelled=e=>clean(e.getAttribute('aria-label') ||
    e.getAttribute('aria-labelledby')?.split(/\s+/).map(k=>document.getElementById(k)?.textContent).join(' '));
  const text=e=>clean(labelled(e)||e.innerText||e.title);
  const owners=new Map();
  for(const el of [...document.querySelectorAll('[aria-controls],[aria-owns],[popovertarget]')].slice(0,300)){
    for(const attr of ['aria-controls','aria-owns','popovertarget']){
      for(const id of (el.getAttribute(attr)||'').split(/\s+/).filter(Boolean)){
        const panel=document.getElementById(id);
        if(panel && !panel.contains(el)){
          if(!owners.has(panel))owners.set(panel,new Set());
          owners.get(panel).add(el);
        }
      }
    }
  }
  const cache=new Map();
  const ancestry=e=>{
    if(!e||e===document.body)return {tree:[],owner:'',ambiguous:false};
    if(cache.has(e.parentElement))return cache.get(e.parentElement);
    const tree=[];
    let owner='',ambiguous=false;
    for(let node=e.parentElement;node && node!==document.body && tree.length<7;node=node.parentElement){
      const role=node.getAttribute('role')||node.localName;
      let kind=({navigation:'nav',banner:'header',contentinfo:'footer',complementary:'aside',alertdialog:'dialog',
        menubar:'menu',details:'menu',region:'section'})[role]||role;
      if(node.hasAttribute('popover'))kind='popover';
      if(node.getAttribute('aria-modal')==='true')kind='dialog';
      const linked=owners.get(node);
      if(linked && !owner){
        const live=[...linked].filter(x=>x.checkVisibility({visibilityProperty:true,opacityProperty:true})&&
          !x.closest('[inert],[hidden],[aria-hidden=true]'));
        if(live.length>1)ambiguous=true;
        if(live.length===1)owner=text(live[0]);
      }
      // Unlabelled navigation flyouts often sit immediately after the disclosure.
      // Do not associate an unrelated sibling outside the same navigation landmark.
      const implicitMenu=node.matches('div,section,[role=group]') &&
          node.closest('nav,[role=navigation],header,[role=menubar]') &&
          node.previousElementSibling?.matches('[aria-haspopup=true],[aria-haspopup=menu]') &&
          node.querySelector('a[href],[role=menuitem]');
      if(!owner && (implicitMenu || node.matches('ul,ol,[role=menu],details'))){
        const trigger=node.matches('details')?node.querySelector(':scope > summary'):node.previousElementSibling;
        if(trigger?.matches('[aria-expanded],[aria-haspopup],summary'))owner=text(trigger);
        if(node.parentElement?.closest('li') && node.parentElement?.closest('nav,[role=menu]'))kind='menu';
      }
      if(!/^(nav|menu|header|main|footer|aside|dialog|form|group|region|section|article|tabpanel|tablist|listbox|toolbar|popover)$/.test(kind))continue;
      const caption=labelled(node) || (/^(section|article|dialog|form|group|tabpanel)$/.test(kind)?
        clean(node.querySelector(':scope > :is(h1,h2,h3,h4,legend,[role=heading])')?.innerText):'');
      if(kind==='section'&&!caption)continue;
      tree.push([kind,caption]);
    }
    const result={tree:tree.reverse(),owner,ambiguous};
    cache.set(e.parentElement,result);
    return result;
  };
  const controls=document.querySelectorAll(selector);
  const stops=document.querySelectorAll('button,summary,textarea,input,select,a[href],[tabindex],[contenteditable=true]');
  const describe=e=>{
    if(!e)return null;
    const path=ancestry(e);
    const title=clean(e.title);
    // A keyboard card may expose a title and a paragraph as one accessible name.
    const headline=e.querySelector('h1,h2,h3,h4,[role=heading]');
    const lines=e.hasAttribute('tabindex') && e.querySelector('p') ? (e.innerText||'').trim().split(/\n+/) : [];
    const heading=clean(headline?.innerText || (lines.length>1 ? lines[0] : ''));
    const pathToken=e.localName==='a' && e.origin===location.origin ? e.pathname+e.search+e.hash : '';
    const category=(e.closest('[role=group],[role=toolbar],[role=radiogroup],fieldset')?.getAttribute('aria-label')||
      e.parentElement?.className||'').toString().match(/\b(filters?|categories|tags?|options?|facets?|chips?)\b/i)?.[1]||'';
    return {...path,title,heading,pathToken,category};
  };
  const notice=[...document.querySelectorAll('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true],[role=region],[role=banner],[role=status]')]
    .filter(e=>e.checkVisibility({visibilityProperty:true,opacityProperty:true}) && !e.closest('[aria-hidden=true]') &&
      /cookie|consent|쿠키|동의/i.test(labelled(e)) && e.querySelector('button,[role=button]'));
  return {controls:indices.map(i=>describe(controls[i])),stops:positions.map(i=>describe(stops[i])),
    consent:notice.length===1};
}

const norm=s=>(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}_]+/gu,' ').trim();
function label(s){
  const name=norm(s)||s?.trim();
  if(/^(?:(open|toggle|mobile|show|main|site) )*(navigation( menu)?|menu)( toggle| button)?$/.test(name))return 'menu';
  return name;
}
const shortcut=/\s*\((?:(?:Ctrl|Shift|Alt|Cmd)\+)*[A-Z0-9]\)\s*$/i;
function aliases(c){
  const values=[label(c.name)];
  const title=label(c.scope?.title?.replace(shortcut,''));
  // Shortened visible labels are acceptable only with a full title that agrees.
  if(title && values[0] && (' '+title+' ').includes(' '+values[0]+' '))values.push(title);
  return values;
}
function focusKey(c){
  const {tree,owner,heading}=c.scope;
  const name=c.role==='other' && heading ? heading : c.name;
  return createHash('sha256').update(JSON.stringify([c.role,norm(name),
    tree.map(([k,n])=>[k,norm(n)]),norm(owner)])).digest('hex');
}
function fingerprint(c,name) {
  if(!name || !c.scope || c.scope.ambiguous || (c.role==='link'&&!c.hrefKey))return null;
  const {tree,owner}=c.scope;
  return createHash('sha256').update(JSON.stringify([c.role,name,tree.map(([k,n])=>[k,norm(n)]),
    label(owner),c.hrefKey||''])).digest('hex');
}

export function bind(controls){
  const map=new Map();
  for(const c of controls){
    const hashes=[...new Set(aliases(c).map(a=>fingerprint(c,a)).filter(Boolean))];
    Object.defineProperty(c,'paths',{value:hashes,configurable:true});
    for(const h of hashes)map.set(h,(map.get(h)||0)+1);
  }
  for(const c of controls){
    const unique=c.paths.find(h=>map.get(h)===1);
    // ID remains a last resort for otherwise identical siblings, never an ordinal.
    c.binding=unique || (c.stable && c.paths[0] && !c.scope.ambiguous?
      fingerprint(c,c.paths[0]+' '+c.stable):null);
  }
}

export function rebind(controls,signature,anchor){
  if(!anchor)throw Error('missing scoped identity');
  const [role,name]=JSON.parse(signature);
  const candidates=controls.filter(c=>c.role===role && c.scope && !c.scope.ambiguous &&
    (c.paths.includes(anchor) || (c.stable && c.paths.some(p=>fingerprint(c,p+' '+c.stable)===anchor))));
  if(candidates.length!==1)throw Error('missing or ambiguous scoped control');
  const match=candidates[0];
  if(!aliases(match).includes(label(name)) && match.binding!==anchor)throw Error('changed control purpose');
  return sig(match);
}

async function attach(page,frame) {
  const stops=frame.paint?.stops||[];
  const info=await page.evaluate(hierarchy,{selector,indices:frame.controls.map(c=>c.index),
    positions:stops.map(c=>c.position)});
  for(const [i,c] of frame.controls.entries()){
    c.scope=info.controls[i];
    if(c.scope?.pathToken)Object.defineProperty(c,'hrefKey',{value:createHash('sha256').update(c.scope.pathToken).digest('hex')});
    if(c.scope)delete c.scope.pathToken;
  }
  for(const stop of info.stops)if(stop)delete stop.pathToken;
  for(const [i,c] of stops.entries())c.scope=info.stops[i];
  if(frame.paint?.focused)frame.paint.focused.scope=stops.find(c=>c.position===frame.paint.focused.position)?.scope;
  if(frame.notice?.count===1 && info.consent)frame.notice.consent=true;
  if(frame.paint){
    for(const stop of frame.paint.stops){
      const scope=stop.scope;
      if(scope && !scope.ambiguous)stop.focusPath=focusKey(stop);
    }
  }
  bind(frame.controls);
}
async function identify(page,frame) {
  await memory.identify(page,frame);
  await attach(page,frame);
}
async function observe(page,frame,bytes) {
  await memory.observe(page,frame,bytes);
  await attach(page,frame);
}

const uncertain=reason=>({defect:null,reason,visual:{status:'insufficient',reason}});
const checked=(defect,reason)=>({defect,reason,visual:{status:'confirmed',reason}});
function accepts(c,t){
  if(!c||c.hidden||c.blocked||c.scope?.ambiguous)return false;
  const kinds=c.scope?.tree.map(([k])=>k)||[];
  if(t.region==='menu' && !kinds.includes('menu') && !c.scope?.owner && !kinds.includes('nav'))return false;
  if(t.region==='submenu' && !c.scope?.owner && !kinds.includes('menu'))return false;
  if(t.region && !['menu','submenu'].includes(t.region) && !kinds.includes(t.region))return false;
  if(t.owner && norm(c.scope?.owner)!==norm(t.owner))return false;
  const allowed={input:['input','textbox','searchbox'],field:['input','textbox','searchbox'],
    textbox:['input','textbox'],'menu item':['link','menuitem','button'],card:['other','button','link']};
  if(t.role!=='control' && !(allowed[t.role]||[t.role]).includes(c.role))return false;
  const name=norm(c.name),want=norm(t.name);
  if(!want)return false;
  if(name===want)return true;
  if(t.role==='card'&&norm(c.scope?.heading)===want)return true;
  const category=norm(c.scope?.category).replace(/ies$/,'y').replace(/s$/,'');
  return t.role==='button' && category && (name+' '+category)===want && !!c.front;
}

export function decide(rule,frames){
  const last=frames.at(-1);
  if(rule.kind==='collapsed' && rule.target==='@consent'){
    if(frames.length!==2 || frames[0].notice?.count!==1 || !frames[0].notice.consent ||
        last.action?.sig!=='key:Escape' || last.notice?.count>1 ||
        (last.notice?.count && !last.notice.consent))return uncertain('같은 동의 안내 영역을 확인할 수 없습니다.');
    return checked(!!last.notice.count,last.notice.count?'안내 영역이 남아 있습니다.':'안내 영역이 닫혔습니다.');
  }
  if(rule.kind==='focus-bound'){
    const t=JSON.parse(rule.target);
    if(t.initial){
      if(frames.length!==2||last.action?.type!=='click'||last.boundary.busy ||
        (t.initial.region==='dialog' && (frames[0].modal.count||last.modal.count!==1)))
        return uncertain('열린 영역을 확인할 수 없습니다.');
      const found=last.paint.stops.filter(c=>c.front && accepts(c,t.initial));
      if(found.length!==1)return uncertain('열린 영역의 포커스 대상을 특정하지 못했습니다.');
      return checked(last.paint.focused?.position!==found[0].position,
        '열린 영역 · 기대 '+t.initial.name+' · 실제 '+(last.focus||'본문'));
    }
    if(t.path && t.sequence && !t.source){
      const key=focusKey;
      const match=c=>c.scope && !c.scope.ambiguous && !c.hidden && !c.blocked && key(c)===t.path;
      const first=frames[0].paint.stops.filter(match);
      const current=last.paint.stops.filter(match);
      const focused=last.paint.focused;
      if(first.length!==1 || current.length>1 || !focused || frames.some(f=>f.boundary.busy) ||
        JSON.stringify(frames.slice(1).map(f=>f.action?.name))!==JSON.stringify(t.sequence))
        return uncertain('원래 영역의 키보드 대상을 구분하지 못했습니다.');
      const ok=current.length===1 && current[0].position===focused.position && (!t.visible||focused.front) &&
        (!t.avoid||!frames.slice(1).some(s=>s.paint.focused?.blocked));
      return checked(!ok,t.sequence.join(' → ')+' · 기대 '+t.name+' · 실제 '+focused.name);
    }
    const request=t.requested;
    if(request && t.sequence){
      const seq=frames.slice(1).map(f=>f.action?.sig);
      if(!seq.length || JSON.stringify(seq)!==JSON.stringify(t.sequence.map(k=>'key:'+k)) ||
         frames.some(f=>f.boundary.busy))return uncertain('요청한 키 입력을 확인할 수 없습니다.');
      const focus=last.paint.focused;
      if(request.owner && last.paint.stops.some(c=>norm(c.name)===norm(request.name) && c.front &&
          (c.scope?.ambiguous || (c.scope?.owner && norm(c.scope.owner)!==norm(request.owner)) || (!c.scope?.owner && c.region))) &&
          !last.paint.stops.some(c=>accepts(c,request)))return uncertain('목표와 다른 상위 메뉴를 관찰했습니다.');
      if(t.origin && norm(frames.at(-2).paint.focused?.name)!==norm(t.origin))
        return uncertain('하위 영역을 연 출발 요소가 다릅니다.');
      const destinations=last.paint.stops.filter(c=>accepts(c,request));
      if(!focus || !focus.name || destinations.length>1 ||
          (last.modal.count && request.region!=='dialog') || frames[0].paint.stops.length===0)
        return uncertain('유일한 목적지 또는 현재 포커스를 확인할 수 없습니다.');
      if(destinations.length===0 && (!request.region || !t.origin)){
        if(request.region || !t.sequence.every(k=>['Tab','Shift+Tab'].includes(k)))return uncertain('요청한 영역에서 목적지를 찾지 못했습니다.');
        return memory.decide(rule,frames);
      }
      const ok=destinations[0]?.position===focus.position && (!request.visible||focus.front);
      return checked(!ok,seq.map(x=>x.slice(4)).join(' → ')+' · 요청 '+request.name+' · 실제 '+focus.name+
        (request.region?' · 영역 '+request.region:''));
    }
  }
  if(rule.kind==='expanded' && rule.target.startsWith('{')){
    const t=JSON.parse(rule.target);
    if(t.kind==='field'&&frames.length===2 && last.modal.count===1){
      const fields=last.paint.stops.filter(c=>c.front && !c.hidden && !c.blocked &&
        ['input','textbox','searchbox'].includes(c.role) && norm(c.name)===norm(t.name));
      const inside=fields.filter(c=>c.scope?.tree.some(([k])=>k==='dialog'));
      if(inside.length===1&&!frames[0].modal.count&&last.action?.type==='click'&&!last.boundary.busy)
        return checked(false,t.name+' 입력란이 열린 대화상자에 표시됐습니다.');
      if(fields.length && !inside.length)return uncertain('입력란과 대화상자의 관계를 확인하지 못했습니다.');
    }
  }
  return memory.decide(rule,frames);
}

export const hooks={...memory,identify,observe,decide,rebind};
export const replay=(url,plan)=>play(url,plan,hooks);
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main(process.argv[2],hooks).catch(e=>{
    if(process.env.FRAMEPICK_QA_DEBUG==='1')console.error(e.stack);
    console.log(JSON.stringify({error:'브라우저에서 요소의 소속을 확인하지 못했습니다.'}));
    process.exitCode=1;
  });
}
