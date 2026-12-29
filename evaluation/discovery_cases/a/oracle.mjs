export async function evaluate(page, id) {
  if (!['uxid-teaching','uxid-key','uxid-toggle'].includes(id)) throw Error('지원하지 않는 검사');
  const result = await page.evaluate(() => {
    const nav = document.querySelector('#mobileMenu');
    const trigger = document.querySelector('button.menu-btn');
    if (!nav || !trigger) throw Error('메뉴가 표시되지 않음');
    const rect = nav.getBoundingClientRect();
    return { visible: rect.width > 0 && rect.height > 0 && getComputedStyle(nav).visibility !== 'hidden',
             expanded: trigger.getAttribute('aria-expanded') };
  });
  const closed = !result.visible && result.expanded === 'false';
  const evidence = (result.visible ? '탐색 메뉴가 계속 보임' : '탐색 메뉴가 숨겨짐') +
                    ' · aria-expanded=' + result.expanded;
  return { defect: !closed, evidence };
}
