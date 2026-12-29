export async function evaluate(page, id) {
  if (!['hdr-keyboard','hdr-cost'].includes(id)) throw Error('지원하지 않는 과제');
  if (id === 'hdr-cost') {
    // Smooth scrolling may continue after the menu has closed.
    await page.waitForFunction(() => {
      const bounds = document.querySelector('#pricing')?.getBoundingClientRect();
      return bounds && bounds.top < innerHeight / 2 && bounds.bottom > 0;
    }, null, {timeout:1600}).catch(() => {});
  }
  const state = await page.evaluate(() => {
    const toggle = document.querySelector('#menuToggle');
    const nav = document.querySelector('#mainNav');
    const section = document.querySelector('#pricing');
    if (!toggle || !nav || !section) throw Error('페이지 구성 요소 누락');
    const rect = section.getBoundingClientRect();
    return {closed:!nav.getClientRects().length, returned:document.activeElement === toggle,
            pricing:rect.top < innerHeight / 2 && rect.bottom > 0};
  });
  const menu = state.closed ? '탐색 메뉴가 닫힘' : '탐색 메뉴가 열린 상태';
  if (id === 'hdr-cost') return {
    defect:!state.closed || !state.pricing,
    evidence:menu + (state.pricing ? ' · 수리 비용 영역이 보임' : ' · 수리 비용 영역이 보이지 않음')
  };
  return {defect:!state.closed || !state.returned,
          evidence:menu + (state.returned ? ' · 여는 버튼에 초점이 있음' : ' · 여는 버튼에 초점이 없음')};
}
