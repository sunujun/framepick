export async function evaluate(page, id) {
  const civic = id.startsWith('civic-');
  const state = await page.evaluate(civic => {
    const nav = document.querySelector(civic ? '#primary-menu' : '#primary-nav');
    const trigger = document.querySelector(civic ? 'button.menu-toggle' : 'button.site-header__toggle');
    if (!nav || !trigger) throw Error('메뉴나 버튼이 없음');
    const links = [...nav.querySelectorAll('a[href]')];
    const visible = links.some(link => {
      const r = link.getBoundingClientRect();
      // A translated drawer can leave a sliver of the link's padding at the
      // viewport edge. Check the actionable center of the link, not that sliver.
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      return r.width > 0 && r.height > 0 && x >= 0 && x < innerWidth && y >= 0 &&
             y < innerHeight && link.contains(document.elementFromPoint(x, y));
    });
    return {visible, expanded:trigger.getAttribute('aria-expanded'),
            returned:document.activeElement === trigger,
            last:document.activeElement === links.at(-1)};
  },civic);
  const closed = !state.visible && state.expanded === 'false';
  const status = closed ? '메뉴 접힘' : '메뉴가 계속 보임';
  switch (id) {
    case 'civic-escape':
      return {defect:!closed || !state.returned, evidence:status + (state.returned ? ' · 여는 버튼에 초점' : ' · 여는 버튼에 초점 없음')};
    case 'civic-updates':
    case 'contractor-offering':
      return {defect:!closed, evidence:status};
    case 'contractor-reverse':
      return {defect:!state.visible || state.expanded !== 'true' || !state.last,
              evidence:status + (state.last ? ' · 마지막 링크에 초점' : ' · 마지막 링크에 초점 없음')};
    default: throw Error('지원하지 않는 시나리오');
  }
}
