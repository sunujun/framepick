export async function evaluate(page,id) {
  const goals={
    'career-return':{returnToOpener:true},
    'career-results':{heading:'#outcomes h2'},
    'krishna-dismiss':{},
    'krishna-skills':{heading:'#skills h2'}
  };
  if (!Object.hasOwn(goals,id)) throw Error('과제 이름을 확인하세요.');
  const goal=goals[id];
  if (goal.heading) {
    await page.waitForFunction(selector=>{
      const title=document.querySelector(selector);
      const box=title?.getBoundingClientRect();
      return !!box && box.top>=0 && box.bottom<=innerHeight &&
        title.checkVisibility({opacityProperty:true,visibilityProperty:true});
    },goal.heading,{timeout:2300}).catch(()=>{});
  }
  const state=await page.evaluate(({career,heading})=>{
    const panel=document.querySelector(career?'#mobileMenu':'#nav-menu');
    const toggle=document.querySelector(career?'button.hamburger':'button#nav-toggle');
    if (!panel?.querySelector('a[href]') || !toggle) throw Error('메뉴 요소를 찾을 수 없습니다.');
    const visible=el=>{
      if (!el?.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const rect=el.getBoundingClientRect();
      const x=rect.left+rect.width/2,y=rect.top+rect.height/2;
      return x>=0 && y>=0 && x<innerWidth && y<innerHeight &&
        el.contains(document.elementFromPoint(x,y));
    };
    return {
      open:[...panel.querySelectorAll('a[href]')].some(visible),
      returned:visible(toggle) && toggle===document.activeElement,
      arrived:!!heading && visible(document.querySelector(heading))
    };
  },{career:id.startsWith('career-'),heading:goal.heading});
  const menu=state.open?'메뉴 링크가 계속 표시됨':'메뉴가 닫힘';
  if (goal.returnToOpener)
    return {defect:state.open || !state.returned,
      evidence:menu+(state.returned?' · 메뉴 버튼에 초점':' · 메뉴 버튼에 초점 없음')};
  if (goal.heading)
    return {defect:state.open || !state.arrived,
      evidence:menu+(state.arrived?' · 목적지 제목 확인':' · 목적지 제목이 보이지 않음')};
  return {defect:state.open,evidence:menu};
}
