export async function evaluate(page,id){
  if(!['montucky-skip','montucky-header'].includes(id)) throw Error('Unknown case');
  return page.evaluate(skip=>{
    const menu=document.querySelector('#mobileMenu');
    const trigger=document.querySelector('#navToggle');
    const first=document.querySelector('.faq-q');
    const active=document.activeElement;
    if(!menu||!trigger||!first||trigger.getAttribute('aria-expanded')!=='false')throw Error('Missing collapsed navigation');
    const place=menu.contains(active)?'닫힌 메뉴의 내부 링크':active===first?'첫 질문':active===trigger?'메뉴 토글':active.tagName;
    return {defect:active!==(skip?first:trigger),evidence:'모바일 메뉴 닫힘 · 키보드 포커스 '+place};
  },id==='montucky-skip');
}
