// Private reference checks. None of these selectors are visible to agents.
const scopes = {
  'bulk-panel': ['#bulkModal', 'close'],
  'compliance-kit': ['#checkoutModal', 'open'],
  'legisly-wait': ['#emailModal', 'email', 'input[type="email"]'],
  'moses-terminal': ['.field-terminal', 'focus', '.ft-close'],
  'tanari-player': ['#player', 'focus', 'button.pback'],
  'hippity-credit': ['#siteCreditModal [role="dialog"]', 'inside'],
  'whiterock-menu': ['#navLinks', 'return', '#menuBtn'],
  'toprak-drawer': ['#nav-menu', 'close'],
  'javed-drawer': ['.nav-links', 'return', 'button.menu-toggle'],
  'miles-menu': ['.nav__links', 'close'],
  'volio-panel': ['#menu', 'return', 'button.navtoggle'],
  'ecogrow-panel': ['#drawer', 'close'],
};

async function state(page, id) {
  if (!Object.hasOwn(scopes,id)) throw Error('Unknown example');
  return page.evaluate(([selector,rule,target])=>{
    const nodes=document.querySelectorAll(selector);
    const panel=nodes[0];
    if (nodes.length>1 || !panel && rule!=='email') throw Error('Unexpected panel count ' + selector);
    const area=rule==='return'?document:panel;
    const controls=target && area?.querySelectorAll(target);
    const expected=controls?.[0];
    if (target && panel && controls?.length!==1) throw Error('Unexpected target count ' + target);
    const visible=el=>{
      if (!el || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const b=el.getBoundingClientRect();
      return b.width>1 && b.height>1 && b.left<innerWidth-1 && b.right>1 && b.bottom>1 && b.top<innerHeight-1;
    };
    const focused=document.activeElement;
    return {rule,open:visible(panel),selected:!!expected && focused===expected && visible(expected),
      inside:!!panel && panel.contains(focused) && visible(focused),visible:visible(expected),
      current:focused.innerText?.trim().slice(0,40)};
  },scopes[id]);
}

export async function checkOpen(page,id) {
  const s=await state(page,id);
  if (['email','open'].includes(s.rule)) {
    if (s.open) throw Error('Panel already open ' + id);
  } else if (!s.open) throw Error('Expected open panel ' + id);
  if (id==='miles-menu' && (!s.inside || !/^about$/i.test(s.current))) throw Error('Missing About focus');
  if (id==='volio-panel' && (!s.inside || !/^what we do$/i.test(s.current))) throw Error('Missing What we do focus');
}

export async function evaluate(page,id) {
  await page.waitForTimeout(380);
  const s=await state(page,id);
  const verdict=(ok,good,bad)=>({defect:!ok,evidence:ok?good:bad});
  if(s.rule==='open')return verdict(s.open,'옵션 선택창 표시','옵션 선택창이 보이지 않음');
  if(s.rule==='email')return verdict(s.open&&s.visible,'대기자 명단 창과 이메일 입력란 표시','명단 창 또는 입력란이 보이지 않음');
  if(s.rule==='inside')return verdict(s.open&&s.inside,'제작자 안내창 안에서 포커스 유지','제작자 안내창 밖으로 포커스 이탈');
  if(s.rule==='focus')return verdict(s.open&&s.inside&&s.selected,'패널 안의 목표 버튼으로 이동','패널 안의 목표 버튼에 도달하지 않음');
  if(s.open)return {defect:true,evidence:'패널이 닫히지 않음'};
  if(s.rule==='return')return verdict(s.selected,'패널 닫힘 · 버튼으로 포커스 복귀','패널 닫힘 · 버튼으로 포커스 미복귀');
  return {defect:false,evidence:'패널 닫힘'};
}
