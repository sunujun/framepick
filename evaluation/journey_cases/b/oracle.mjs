export async function evaluate(page,id){
  if(id==='gallery-sixth'||id==='gallery-first'){
    const target=id==='gallery-first'?1:6;
    const state=await page.evaluate(()=>{
      const slide=document.querySelector('#glightbox-body .current img');
      return {image:slide?.getAttribute('src')?.split('/').pop(),
              close:document.activeElement===document.querySelector('#glightbox-body button.gclose'),
              actual:document.activeElement?.getAttribute('aria-label')||document.activeElement?.tagName};
    });
    if(state.image!=='gm'+target+'.jpg')throw Error('Gallery slide not reached');
    return {defect:!state.close,evidence:target+'번째 사진 · 두 번째 Tab 직후 포커스 '+state.actual};
  }
  if(!['dialog-tip','dialog-dismiss'].includes(id)) throw Error('Unknown scenario '+id);
  const state=await page.evaluate(()=>{
    const modal=document.querySelector('[data-a11y-dialog="my-dialog"]');
    const trigger=document.querySelector('[data-a11y-dialog-show="my-dialog"]');
    const tip=document.querySelector('#email-tip');
    if(!modal||!trigger||!tip)throw Error('Missing fixture');
    return {open: modal.getAttribute('aria-hidden')!=='true' && modal.getClientRects().length>0,
      tip:tip.matches(':popover-open'), back:document.activeElement===trigger};
  });
  return {defect:id==='dialog-tip'?(!state.open||state.tip):(state.open||!state.back),evidence:
    '이메일 창 '+(state.open?'열림':'닫힘')+' · 도움말 '+(state.tip?'열림':'닫힘')+' · 최초 버튼으로 포커스 '+(state.back?'복귀':'미복귀')};
}
