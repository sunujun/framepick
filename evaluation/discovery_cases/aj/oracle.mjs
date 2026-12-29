// Ground truth only. The route planner never receives these selectors.
const rules = {
  'kiwi-help': ['#modal-overlay', 'close'],
  'ahornberg-album': ['[id="5mai26Modal"]', 'close'],
  'allen-contact': ['#contactModal', 'inside'],
  'macrofx-notes': ['#scratchOverlay', 'close'],
  'aegis-dialog': ['#emergencyModal', 'return', '#openEmergencyModalBtn'],
  'navify-panel': ['#signUpModal', 'open'],
  'formula-panel': ['#modal-backdrop', 'field', '#f-name'],
  'apex-consent': ['#consent', 'close'],
  'orfeus-papers': ['.nav-item--more .nav-dropdown', 'submenu', '.nav-item--more .nav-dropdown a[href="papers.html"]'],
  'vormiq-mobile': ['.nav__mobile', 'close'],
  'mirr-mobile': ['#nav-mobile-panel', 'inside'],
  'mbachu-drawer': ['#mobile-nav', 'return', '#hamburger-btn'],
};
async function state(page,id) {
  if (!Object.hasOwn(rules,id)) throw Error('Unknown scenario');
  return page.evaluate(([panel,rule,control])=>{
    const element=document.querySelector(panel);
    const target=control && document.querySelector(control);
    if(!element || (control && !target)) throw Error('Fixture mismatch '+panel);
    const shown=e=>{
      const b=e.getBoundingClientRect();
      if(b.width<1 || b.height<1 || b.right<=0 || b.left>=innerWidth || b.bottom<=0 || b.top>=innerHeight) return false;
      for(let p=e;p;p=p.parentElement){
        const cs=getComputedStyle(p);
        if(cs.visibility!=='visible' || +cs.opacity===0 || cs.display==='none')return false;
      }
      return true;
    };
    return {rule,open:shown(element),inside:element.contains(document.activeElement),
      selected:target===document.activeElement,field:!!target && shown(target),
      more:document.activeElement.matches('.nav-item--more > .nav-link'),
      text:element.innerText.slice(0,180)};
  },rules[id]);
}
export async function checkOpen(page,id) {
  const s=await state(page,id);
  if(s.rule==='submenu') {
    if(!s.more)throw Error('Missing menu focus');
  } else if(['open','field'].includes(s.rule)) {
    if(s.open)throw Error('Dialog already open');
  } else if(!s.open || (id==='kiwi-help' && !/how to build an empire/i.test(s.text))) {
    throw Error('Failed to open '+id);
  }
}
export async function evaluate(page,id) {
  await page.waitForTimeout(360);
  const s=await state(page,id);
  const result=(ok,good,bad)=>({defect:!ok,evidence:ok?good:bad});
  if(s.rule==='inside')return result(s.open&&s.inside,'탐색 영역 안으로 포커스 이동','탐색 영역에 포커스 없음');
  if(s.rule==='submenu')return result(s.open&&s.selected,'Papers 하위 링크로 이동','Papers 하위 링크에 포커스 없음');
  if(s.rule==='open')return result(s.open,'양식 표시','양식이 보이지 않음');
  if(s.rule==='field')return result(s.open&&s.field,'편집창과 이름 입력란 표시','이름 입력란이 보이지 않음');
  if(s.open)return {defect:true,evidence:'패널이 열려 있음'};
  if(s.rule==='return')return result(s.selected,'패널 닫힘 · 포커스 복귀','패널 닫힘 · 포커스 미복귀');
  return {defect:false,evidence:'패널 닫힘'};
}
