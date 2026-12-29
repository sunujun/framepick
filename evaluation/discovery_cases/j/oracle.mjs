export async function evaluate(page,id){
  if(!['bylx-restore','bylx-dismiss'].includes(id)) throw Error('Unknown case');
  return page.evaluate(card=>{
    const panel=document.getElementById(card?'casestudy-gas-modal':'contact-modal');
    const opener=document.querySelector(card?'[data-modal-target="casestudy-gas-modal"]':'button.about-cta');
    if(!panel||!opener)throw Error('Missing control');
    const visible=panel.checkVisibility({opacityProperty:true,visibilityProperty:true});
    const returned=document.activeElement===opener;
    return {defect:visible||(card&&!returned),evidence:(card?'자동화 상세':'문의')+' 창 '+(visible?'열림':'닫힘')+(card?' · 실행 카드로 포커스 '+(returned?'복귀':'미복귀'):'')};
  },id==='bylx-restore');
}
