export async function evaluate(page, id) {
  return page.evaluate(id => {
    const toggle = document.querySelector('.mobile-menu-toggle');
    const menu = document.querySelector('ul.nav-menu');
    const theme = document.getElementById('theme-toggle');
    if (!menu || !theme || !toggle?.getClientRects().length) throw Error('Missing mobile header');
    const closed = menu.getBoundingClientRect().right < 1 && toggle.getAttribute('aria-expanded') === 'false';
    if (id === 'hc-tab') {
      if (!closed) throw Error('Navigation must stay closed');
      const focus = document.activeElement;
      const rect = focus.getBoundingClientRect();
      const hit = document.elementFromPoint(rect.left + rect.width/2, rect.top + rect.height/2);
      const visible = focus === theme && focus.contains(hit);
      return {defect: !visible, evidence: visible ? '테마 전환 버튼에 포커스' :
        (menu.contains(focus) ? '접힌 메뉴 안의 링크에 포커스' : '테마 전환 버튼에 포커스가 없음')};
    }
    if (id === 'hc-dismiss') return {defect: !closed, evidence: closed ?
      '모바일 메뉴가 화면 밖으로 접히고 aria-expanded=false' : '모바일 메뉴가 닫히지 않음'};
    throw Error('Unknown case');
  }, id);
}
