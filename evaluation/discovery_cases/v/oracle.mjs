export async function evaluate(page,id) {
  const headings={
    'sundara-properties':'#rentals-heading',
    'sundara-acquisition':'#process-heading'
  };
  if (!Object.hasOwn(headings,id)) throw Error('과제 이름을 확인하세요.');
  const heading=headings[id];
  {
    // Anchor navigation uses smooth scrolling followed by an opacity transition.
    await page.waitForFunction(selector=>{
      const h=document.querySelector(selector);
      const r=h?.getBoundingClientRect();
      return !!r && r.top>=0 && r.bottom<=innerHeight && getComputedStyle(h).opacity==='1';
    },heading,{timeout:2700}).catch(()=>{});
  }
  const state=await page.evaluate(heading=>{
    const panel=document.querySelector(':is(#navMobile,#mobile-menu)');
    if (!panel?.querySelector('a[href]')) throw Error('메뉴 링크를 찾을 수 없습니다.');
    const visible=el=>{
      if (!el?.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r=el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
    };
    const open=[...panel.querySelectorAll('a[href]')].some(visible);
    const h=heading && document.querySelector(heading);
    const arrived=visible(h);
    return {open,arrived};
  },heading);
  const menu=state.open?'메뉴 링크가 계속 표시됨':'메뉴가 닫힘';
  return {defect:state.open || !state.arrived,
    evidence:menu+(state.arrived?' · 목적지 제목 확인':' · 목적지 제목이 화면에 없음')};
}
