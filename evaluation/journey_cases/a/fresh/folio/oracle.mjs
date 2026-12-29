export async function evaluate(page,id){
 if(!['ij-escape','ij-projects'].includes(id))throw Error('지원하지 않는 탐색');
 // The original release uses smooth scrolling. Let CSS transitions finish before scoring.
 await page.waitForFunction(() => {
  const node=document.querySelector('.site-header nav');
  return node&&getComputedStyle(node).opacity==='0';
 },null,{timeout:390}).catch(()=>{});
 if(id==='ij-projects')await page.waitForFunction(() => {
  const r=document.querySelector('#projects')?.getBoundingClientRect();
  return !!r && r.top>=-5 && r.top<innerHeight*.6;
 },null,{timeout:1400}).catch(()=>{});
 const state=await page.evaluate(()=>{
   const toggle=document.querySelector('.site-header .nav-toggle');
   const nav=document.querySelector('.site-header nav');
   if(!nav||!toggle)throw Error('메뉴를 불러오지 못함');
   const css=getComputedStyle(nav);
   const rect=document.querySelector('#projects')?.getBoundingClientRect();
   return {collapsed:toggle.getAttribute('aria-expanded')==='false'&&css.pointerEvents==='none'&&Number(css.opacity)<.05,
           projects:!!rect&&rect.top>=-5&&rect.top<window.innerHeight*.6};
 });
 const evidence=state.collapsed?'메뉴가 접히고 링크를 누를 수 없음':'내비게이션 메뉴가 열린 상태로 남음';
 if(id==='ij-escape')return {defect:!state.collapsed,evidence};
 return {defect:!state.collapsed||!state.projects,evidence:evidence+(state.projects?' · Projects 영역으로 이동함':' · Projects 영역 미도달')};
}
