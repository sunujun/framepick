export async function evaluate(page,id) {
  if (!['malin-dismiss', 'malin-grounds'].includes(id)) throw Error('검사 항목이 다릅니다.');
  const {closed, returned} = await page.evaluate(() => {
    const drawer = document.querySelector('#nav-drawer');
    const button = document.querySelector('#nav-toggle');
    if (!drawer || !button) throw Error('탐색 패널이나 버튼이 없습니다.');
    return {
      closed: drawer.getClientRects().length === 0 && drawer.getAttribute('aria-hidden') === 'true'
        && button.getAttribute('aria-expanded') === 'false',
      returned: document.activeElement === button
    };
  });
  let evidence = closed ? '모바일 탐색 창이 닫힘' : '모바일 탐색 창이 계속 열려 있음';
  if (id === 'malin-grounds') return {defect: !closed, evidence};
  evidence += returned ? ' · 여는 버튼에 초점이 있음' : ' · 여는 버튼에 초점이 없음';
  return {defect: !closed || !returned, evidence};
}
