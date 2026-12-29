export async function evaluate(page,id) {
  const destinations={
    'arth-catalogue':{selector:'h1.shop-header__title', heading:'Shop', filters:true},
    'arth-story':{selector:'section.about-hero h1', heading:'Where Heritage Meets the Hand'}
  };
  if (!Object.hasOwn(destinations,id)) throw Error('요청한 목적지를 확인하세요.');
  // Both links dismiss the menu, even when navigation fails. Check the rendered
  // heading and that its center is visible, not the URL or the selected link.
  const state=await page.evaluate(({selector,heading,filters})=>{
    const panel=document.getElementById('mobileMenu');
    if (!panel?.querySelector('a[href]')) throw Error('메뉴를 찾을 수 없습니다.');
    const visible=element=>{
      if (!element?.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const box=element.getBoundingClientRect();
      const x=box.left+box.width/2, y=box.top+box.height/2;
      return x>=0 && y>=0 && x<innerWidth && y<innerHeight &&
        element.contains(document.elementFromPoint(x,y));
    };
    const title=document.querySelector(selector);
    const headingVisible=visible(title) && title.innerText.trim().replace(/\s+/g,' ')===heading;
    const reached=headingVisible && (!filters ||
      [...document.querySelectorAll('.shop-filters button[data-filter]')].some(visible));
    return {open:[...panel.querySelectorAll('a[href]')].some(visible),reached};
  },destinations[id]);
  const description=state.open?'메뉴 링크가 계속 표시됨':'메뉴가 닫힘';
  const destination=destinations[id].filters?'전체 상품 제목과 분류 필터':'브랜드 소개 제목';
  return {defect:state.open || !state.reached,
    evidence:description+' · '+destination+(state.reached?' 확인':' 미확인')};
}
