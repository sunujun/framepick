export async function evaluate(page,id){
  await page.waitForTimeout(350);
  return page.evaluate(id=>{
    const shown=key=>{
      const el=document.getElementById(key);
      if (!el)throw Error("Missing expected control");
      return el.getClientRects().length>0&&getComputedStyle(el).visibility!=="hidden";
    }
    const panel=key=>shown(key)?"열림":"닫힘";
    if(id==="tempo-history-escape")return {defect:shown("history-panel"),evidence:"세션 기록 패널 "+panel("history-panel")};
    if(id==="tempo-history-focus"){
      const active=document.activeElement;
      return {defect:shown("history-panel")||active!==document.getElementById("history-toggle"),
        evidence:"기록 패널 "+panel("history-panel")+" · 포커스 "+(active===document.body?"문서 본문":active.getAttribute("aria-label")||active.tagName)};
    }
    if(id==="tempo-presets-escape"||id==="tempo-presets-button")return {defect:shown("presets-drawer"),evidence:"프리셋 패널 "+panel("presets-drawer")};
    if(id==="tempo-settings-escape")return {defect:shown("tempo-settings-drawer"),evidence:"설정 패널 "+panel("tempo-settings-drawer")};
    throw Error("Unknown scenario");
  },id);
}
