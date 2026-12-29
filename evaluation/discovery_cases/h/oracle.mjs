export async function evaluate(page,id){
  if(id==='portfolio-quick'){
    const open=await page.locator('#cmd-palette').evaluate(el=>el.checkVisibility({opacityProperty:true,visibilityProperty:true}));
    return {defect:open,evidence:'빠른 탐색 창 '+(open?'열림':'닫힘')};
  }
  if(id==='portfolio-tools'){
    return page.evaluate(()=>{
      const panel=document.querySelector('#skills-frontend');
      if(!panel?.classList.contains('active')) throw Error('Expected active panel');
      const tags=[...panel.querySelectorAll('.skill-tag')];
      if(!tags.length)throw Error('Missing technology list');
      const visible=tags.filter(el=>el.checkVisibility({opacityProperty:true,visibilityProperty:true})).length;
      return {defect:visible===0,evidence:'선택된 웹 개발 패널 불투명도 '+getComputedStyle(panel).opacity+' · 표시된 기술 '+visible+'개'};
    });
  }
  if(!['okane-progress','okane-help'].includes(id)) throw Error('Unknown case');
  return page.evaluate(history=>{
    const overlay=document.getElementById(history?'recordsModalOverlay':'helpModalOverlay');
    const trigger=document.querySelector(history?'button[onclick="openRecordsModal()"]':'button[onclick="openHelpModal()"]');
    if(!overlay || !trigger) throw Error('Missing dialog or opener');
    const visible=overlay.getClientRects().length>0&&getComputedStyle(overlay).visibility!=='hidden';
    const returned=document.activeElement===trigger;
    return {defect:visible||(history&&!returned),evidence:(history?'학습 기록':'사용 설명')+' 창 '+(visible?'열림':'닫힘')+(history?' · 실행 버튼으로 포커스 '+(returned?'복귀':'미복귀'):'')};
  },id==='okane-progress');
}
