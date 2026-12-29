// Only offer named, unambiguous reveal controls. The model returns an index,
// never JavaScript, an arbitrary selector, or a destination.
export async function choices(page) {
  const names=await page.evaluate(()=>{
    const allowed=/^(?:(?:통합|전체|작업|빠른|상세|고급|메인|옵션|사용자|사이드)\s*)?(?:검색(?:창)?|메뉴|필터|정렬|도움말|목차|더보기|미리보기)(?:\s*열기)?$|^(?:open |show )?(?:global |quick |advanced |main |more )?(?:search|menu|filters?|sort|help|preview|options)$/i;
    const list=[];
    for(const b of document.querySelectorAll("button,[role=button]")){
      if(b.closest("a,form,[inert],[aria-disabled=true],[aria-hidden=true]") ||
         b.matches(":disabled,[form],[formaction],[popovertargetaction=hide]") || b.form) continue;
      const label=b.getAttribute("aria-label")||b.innerText?.trim();
      if(!label || label.length>50 || !allowed.test(label))continue;
      const r=b.getBoundingClientRect(),hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
      if(!hit || !b.contains(hit) || getComputedStyle(b).opacity==="0")continue;
      list.push({label,tag:b.tagName==="BUTTON"?"button":"[role=button]",aria:b.hasAttribute("aria-label")});
      if(list.length===40)break;
    }
    return list;
  });
  const result=[];
  for (const {label,tag,aria} of names) {
    if(names.filter(n=>n.label===label).length!==1)continue;
    const selector=tag+(aria?'[aria-label='+JSON.stringify(label)+']':':text-is('+JSON.stringify(label)+')')+':visible';
    if(await page.locator("css="+selector).count()===1)result.push({selector,label});
    if(result.length===12)break;
  }
  return result;
}
