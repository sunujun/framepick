// This function runs in Chromium. Never execute model-supplied code or selectors.
export function observe({checks,selector,targets,goal,prior,actions}){
 const norm=x=>String(x??'').normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
 const words=x=>norm(x).match(/[\p{N}\p{L}]{2,}/gu)||[];
 const visible=e=>{
   if(!e||e.closest('template')||!e.getClientRects().length)return false;
   if(e.checkVisibility&&!e.checkVisibility({opacityProperty:true,visibilityProperty:true}))return false;
   const b=e.getBoundingClientRect();
   if(b.width<1||b.height<1||getComputedStyle(e).visibility==='hidden')return false;
   for(let s=e;s&&s!==document;s=s.parentElement)if(getComputedStyle(s).opacity==='0')return false;
   return true;
 };
 const attrs=e=>e?[e.tagName,e.id,e.getAttribute('class'),e.getAttribute('aria-label'),e.getAttribute('role')].join(' ').toLowerCase():'';
 const compact=e=>norm(e?.innerText).slice(0,160);
 const nodes=[...document.querySelectorAll(selector)];
 const note=(pass,why)=>({pass,why});
 const missing=why=>note(null,why||'검증 대상 불명확');
 // Group repeated siblings, including hidden elements. Do not select a group by
 // the expected number, or replace a missing list with a page-wide text search.
 function groupFor(noun){
   const groups=[];
   const want=words(noun).map(w=>w.replace(/s$/,''));
   const item=/\b(?:item|project|result|listing|product|card|article|tile|row|entry|post|tool|book|work|news|record|task|dish|pattern|gallery|event|photo|entry|cell|course|effect|story|member)s?\b/i;
   for(const parent of [...document.body.querySelectorAll('*')].slice(0,6000)){
     if(!parent.children.length||parent.closest('header,nav,footer,button,select,option,script,style,template,svg,[role=tablist],form[hidden]'))continue;
     const pa=attrs(parent).replace(/[_-]/g,' ');
     if(/\b(?:filters?|nav|pagination|controls?|tabs?|sort|actions|buttons?|social|badges?|tags?|labels?|modal|sidebar|menu)\b/.test(pa))continue;
     const siblings=new Map();
     for(const el of parent.children){
       if(el.matches('script,template,style,button,option,svg,input,select,label,link,nav,footer,header,br,hr,[role=tab],[role=button],h1,h2,h3,h4'))continue;
       const name=el.tagName;
       if(!siblings.has(name))siblings.set(name,[]);
       siblings.get(name).push(el);
     }
     for(const [tag,kids] of siblings){
       const sample=kids[0], a=attrs(sample).replace(/[_-]/g,' ');
       const isItem=item.test(a)||['ARTICLE','LI','TR'].includes(tag);
       const container=/\b(?:list|grid|gallery|results|catalog|tbody|feed|items|products|cards|posts|projects|table|collection|entries|tiles|portfolio)\b/.test(pa);
       if(!isItem&&!container&&kids.length<3)continue;
       if(!isItem&&!container&&!sample.querySelector('h2,h3,h4,strong,img,p'))continue;
       const hit=want.some(w=>a.includes(w)||pa.includes(w));
       let score=(isItem?6:0)+(container?6:0)+(hit?6:0)+(sample.querySelector('h2,h3,h4,strong,img')?3:0)+
         (tag==='ARTICLE'||tag==='TR'?4:0)+Math.min(4,kids.length-1);
       if(kids.length===1&&!isItem)score-=6;
       if(/(wrap|inner|body|head|title|description|icon|col|meta|detail|content|actions|info|price|section|label)\b/.test(a)&&!container)score-=7;
       if(kids.every(k=>k.matches('a[href]')&&!k.querySelector('img,h2,h3,h4,p'))&&!isItem)score-=6;
       if(!visible(parent)&&parent.children.length&&getComputedStyle(parent).display==='none')score-=8;
       const key=pa+' / '+tag+' '+(sample.classList[0]||'');
       if(prior?.key===key)score+=10;
       const shown=kids.filter(visible);
       if(score>=9)groups.push({score,key,shown,parent});
     }
   }
   groups.sort((a,b)=>b.score-a.score);
   if(!groups.length)return null;
   if(groups[1]?.score===groups[0].score&&groups[1].parent!==groups[0].parent)return null;
   return groups[0];
 }
 const count=checks.find(c=>c.kind==='count');
 const list=count?groupFor(count.target):null;
 const txt=norm(document.body.innerText);
 function outputContains(raw){
   const part=norm(raw);
   if(!part)return null;
   if(list)return list.shown.some(k=>norm(k.innerText).includes(part));
   if(!txt.includes(part))return false;
   const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     const e=n.parentElement;
     if(!e||!norm(n.nodeValue)||e.closest('script,style,template,svg,textarea,select'))continue;
     if(actions.some(a=>nodes[a.i-1]?.contains(e)))continue;
     if((norm(n.nodeValue).includes(part)||norm(e.innerText).includes(part))&&visible(e))return true;
   }
   return false;
 }
 function inspect(c,idx){
   const {kind,target,value}=c;
   const el=nodes[targets[idx]-1];
   const input=el?.control||el;
   if(kind==='text'||kind==='absent'){
     if(!txt.length||!document.body.children.length)return missing('화면을 읽을 수 없음');
     const hit=outputContains(target);
     return note(kind==='text'?hit:!hit,target+' '+(hit?'표시됨':'없음'));
   }
   if(kind==='path')return note(location.pathname.includes(target),'경로 일치 여부');
   if(kind==='count'){
     if(!list){
       if(prior?.key&&prior.hook){
         const p=document.getElementById(prior.hook);
         if(p&&!p.children.length)return note(+value===0,'결과 0개 · 기대 '+value);
       }
       return missing('반복 항목을 특정하지 못함');
     }
     const choice=actions.filter(a=>a.op==='click').at(-1)?.ref;
     const label=norm(choice?.name).replace(/^[^\p{L}\p{N}]+|[\s\d()\[\]]+$/gu,'').trim();
     const categories=list.shown.map(el=>norm(el.dataset.category||el.dataset.cat||el.dataset.type||
       el.querySelector('[class*="category"],[class~="cat"],[data-category]')?.innerText));
     const others=label && categories.includes(label) && categories.every(Boolean) &&
       /only|exclusively|만\s/.test(norm(goal)) ? categories.filter(x=>x!==label).length:0;
     return note(list.shown.length===+value&&!others,target+' '+list.shown.length+'개 · 기대 '+value+(others?' · 다른 분류 '+others+'개':''));
   }
   if(kind==='ready'){
     const overlay=[...document.querySelectorAll('[aria-busy=true],[role=progressbar],[role=status],div,section,aside,main')].find(e=>{
       if(!/(?:load(?:ing|er)|spinner|splash|preload|progressbar|skeleton)/i.test(attrs(e))&&!e.matches('[aria-busy=true]'))return false;
       if(!visible(e))return false;
       const r=e.getBoundingClientRect();
       return (r.width>=innerWidth*.45&&r.height>=innerHeight*.35)||e.matches('[aria-busy=true],[role=progressbar]')||
         e.contains(document.elementFromPoint(innerWidth/2,innerHeight/2));
     });
     if(!overlay&&!txt&&!document.querySelector('canvas,video,img'))return missing('빈 화면');
     return note(!overlay,overlay?'로딩 화면 유지':'로딩 화면 해제');
   }
   if(kind==='badge'){
     const options=[];
     for(const e of document.querySelectorAll('a,button,span,strong,output,b,[role=status],[aria-live],div,[data-count],sup')){
       const attr=attrs(e), around=attr+' '+attrs(e.parentElement);
       if(!/count|qty|quantity|cart|basket|badge|total|progress|wish|fav|completed|score|number/.test(around)&&!words(target).some(w=>attr.includes(w)))continue;
       if(!visible(e))continue;
       const v=compact(e)||norm(e.getAttribute('aria-label'));
       if(v.length>64||!v||!/\d/.test(v))continue;
       const hint=words(target).some(w=>around.includes(w))?4:0;
       options.push({v,s:hint+(/count|qty|badge|quantity|completed|score|number/.test(attr)?4:0)+(/^\d+$/.test(v)?2:0)});
     }
     options.sort((a,b)=>b.s-a.s);
     if(!options.length)return missing('수량 표시를 특정하지 못함');
     const best=options[0];
     if(options.some(o=>o.s===best.s&&o.v!==best.v))return missing('수량 후보가 여러 개임');
     const n=best.v.match(/\d+/)?.[0];
     return note(+n===+value,target+' '+n+' · 기대 '+value);
   }
   if(kind==='valid'&&/^form$|^폼$/i.test(target)){
     const forms=[...document.forms].filter(visible);
     if(forms.length!==1)return missing();
     const invalid=forms[0].querySelector(':invalid');
     return note(!invalid,invalid?'폼 유효성 실패':'폼 유효성 통과');
   }
   if(kind==='option'&&!input){
     const selects=[...document.querySelectorAll('select')].filter(visible);
     if(selects.length!==1)return missing('선택 목록이 여러 개임');
     return note([...selects[0].options].some(o=>!o.disabled&&norm(o.textContent).includes(norm(value))),target+' 선택지 대조');
   }
   if(!input)return missing(target+' 항목을 특정하지 못함');
   if(kind==='value'&&'value' in input)return note(norm(input.value)===norm(value),target+' 입력값 대조');
   if(kind==='focus')return note(input===document.activeElement,target+' 포커스 '+(input===document.activeElement?'일치':'불일치'));
   if(['invalid','valid'].includes(kind)){
     if(!input.validity||!input.willValidate)return missing();
     const pass=input.validity.valid&&input.getAttribute('aria-invalid')!=='true';
     return note(kind==='valid'?pass:!pass,target+(pass?' 유효':' 유효성 실패'));
   }
   if(kind==='option'){
     if(!input.options)return missing('선택 목록을 찾지 못함');
     const found=[...input.options].some(o=>!o.disabled&&norm(o.textContent).includes(norm(value)));
     return note(found,target+' 선택지 '+(found?'있음':'없음'));
   }
   if(kind==='error'){
     const style=getComputedStyle(input);
     const red=[style.borderColor,style.outlineColor,style.boxShadow].some(v=>{
       const rgb=v.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
       return rgb&&+rgb[1]>140&&+rgb[1]>+rgb[2]*1.5&&+rgb[1]>+rgb[3]*1.3;
     });
     const warning=[...input.parentElement.querySelectorAll('[role=alert],[class*="error"],[class*="warning"],[aria-live]')].some(n=>n!==input&&visible(n)&&compact(n));
     return note(red||warning||input.getAttribute('aria-invalid')==='true',target+' 오류 표시 '+(red||warning?'확인':'미확인'));
   }
   if(['selected','unselected','checked','unchecked'].includes(kind)){
     let flag=input.checked;
     if(typeof flag!=='boolean'){
       const aria=['aria-pressed','aria-checked','aria-selected'].find(k=>input.hasAttribute(k));
       if(aria)flag=input.getAttribute(aria)==='true';
       else if(/\b(active|checked|filled|selected|liked|chosen|favorited)\b/.test(attrs(input)))flag=true;
       else return missing('선택 여부를 검증할 수 없음');
     }
     return note(flag===['selected','checked'].includes(kind),target+(flag?' 선택됨':' 선택 해제됨'));
   }
   return missing('지원하지 않는 조건');
 }
 const results=checks.map(inspect);
 return {results,key:list?.key,hook:list?.parent?.id};
}
