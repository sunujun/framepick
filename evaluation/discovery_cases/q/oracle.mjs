export async function evaluate(page,id) {
  if (!['voces-escape','voces-team'].includes(id))
    throw Error('과제를 확인하세요.');
  const state=await page.evaluate(()=>{
    const heading=document.querySelector('h1');
    const panel=document.getElementById('menu-popup');
    const opener=document.getElementById('menu-toggle');
    if (!heading || !panel || !opener || !panel.querySelector('a[href]'))
      throw Error('현재 화면의 탐색 메뉴와 제목을 확인하세요.');
    const visible=el=>{
      const r=el.getBoundingClientRect();
      const x=r.left+r.width/2,y=r.top+r.height/2;
      return el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
        el.contains(document.elementFromPoint(x,y));
    };
    return {
      open:visible(panel) || [...panel.querySelectorAll('a[href]')].some(visible),
      returned:visible(opener) && opener===document.activeElement,
      team:visible(heading) && heading.textContent.trim()==='Personas del Proyecto'
    };
  });
  const menu=state.open?'메뉴가 계속 표시됨':'메뉴가 닫힘';
  if (id==='voces-escape')
    return {defect:state.open || !state.returned,
      evidence:menu+(state.returned?' · 메뉴 버튼에 초점 복귀':' · 메뉴 버튼에 초점이 보이지 않음')};
  return {defect:state.open || !state.team,
    evidence:menu+(state.team?' · 참여자 페이지 제목 확인':' · 참여자 페이지 제목 미확인')};
}
