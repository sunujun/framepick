export async function evaluate(page, id) {
  if (!['csp-dismiss', 'csp-studies'].includes(id)) throw Error('과제를 확인하세요.');
  if (id === 'csp-studies') {
    await page.waitForFunction(() => {
      const rect = document.querySelector('#work h2')?.getBoundingClientRect();
      return rect && rect.top >= 0 && rect.bottom < innerHeight;
    }, null, {timeout:1800}).catch(() => {});
  }
  const state = await page.evaluate(() => {
    const menu = document.querySelector('details.mobnav');
    const trigger = menu?.querySelector('summary');
    const panel = menu?.querySelector('nav');
    const title = document.querySelector('#work h2');
    if (!trigger || !panel || !title) throw Error('메뉴 또는 작업 사례 제목이 없습니다.');
    const rect = title.getBoundingClientRect();
    const heading = rect.top >= 0 && rect.bottom < innerHeight &&
                    title.checkVisibility({opacityProperty:true,visibilityProperty:true});
    // Chromium keeps a layout rectangle inside a collapsed details element.
    // Check the disclosure state and whether the browser paints that subtree.
    const shown = panel.checkVisibility({contentVisibilityAuto:true,opacityProperty:true,visibilityProperty:true});
    return {closed:!menu.open && !shown,
            returned:document.activeElement === trigger, heading};
  });
  const label = state.closed ? '메뉴가 닫힘' : '메뉴가 열려 있음';
  if (id === 'csp-studies') return {
    defect:!state.closed || !state.heading,
    evidence:label + (state.heading ? ' · 작업 사례 제목이 보임' : ' · 작업 사례 제목이 보이지 않음')
  };
  return {defect:!state.closed || !state.returned,
          evidence:label + (state.returned ? ' · 메뉴를 연 요소로 초점 복귀' : ' · 초점이 복귀하지 않음')};
}
