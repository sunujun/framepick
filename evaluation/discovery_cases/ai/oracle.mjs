// Private DOM checks. The agent never receives the selectors or expected results.
const cases = {
  'nav-atelier':    ['.menu-toggle', '#mobile-menu', 'restore'],
  'nav-initiative': ['#menuToggle', '#sidebarNav', 'close'],
  'nav-bakery':     ['.mobile-menu-btn', '.mobile-nav-menu', 'restore'],
  'nav-calculator': ['.menu-btn', 'nav', 'open'],
  'nav-caccio':     ['.nav-toggle', '#nav-links', 'first'],
  'nav-chef':       ['#menu-toggle', '#primary-nav', 'close'],
  'nav-cabins':     ['#menu-btn', '#primary-nav', 'restore'],
  'nav-sundaram':   ['#navBurger', '#navOverlay', 'restore'],
  'nav-dominguez':  ['#nav-toggle', '#nav-menu', 'close'],
  'nav-cookies':    ['#navToggle', '#mobileMenu', 'close'],
  'nav-voyage':     ['#burger', '#mobileMenu', 'close'],
  'nav-mark':       ['#nav-hamburger', '#nav-links', 'restore'],
};

export async function observe(page, id) {
  if (!Object.hasOwn(cases, id)) throw Error('Unknown menu task');
  return page.evaluate(([opener, panel, mode]) => {
    const visible = el => {
      if (!el?.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false;
      const r = el.getBoundingClientRect();
      const x = r.x + r.width / 2, y = r.y + r.height / 2;
      return r.width > 0 && r.height > 0 && x >= 0 && x < innerWidth &&
        y >= 0 && y < innerHeight && el.contains(document.elementFromPoint(x,y));
    };
    const button = document.querySelector(opener);
    const active = document.activeElement;
    const elements = [...document.querySelectorAll(panel)];
    const links = elements.flatMap(nav => [...nav.querySelectorAll('a[href]')]);
    if (!button || !links.length) throw Error('Missing menu or navigation button');
    const opened = links.some(visible);
    const calculators = links.some(el => visible(el) && /^calculators$/i.test(el.innerText.trim()));
    const first = visible(links[0]) && /^profile$/i.test(links[0].innerText.trim()) && active === links[0];
    const local = elements.some(el => el.contains(active)) && visible(active);
    return {mode, opened, calculators, local, first, restored:active === button && visible(button)};
  }, cases[id]);
}

export async function evaluate(page,id) {
  const s = await observe(page,id);
  if (s.mode === 'open') return {
    defect:!s.calculators,
    evidence:s.calculators ? 'Calculators 링크 표시' : 'Calculators 링크 미표시',
  };
  if (s.mode === 'first') return {
    defect:!s.first,
    evidence:s.first ? '첫 링크 Profile로 포커스 이동' : '첫 링크 Profile로 포커스가 이동하지 않음',
  };
  const notes = [s.opened ? '메뉴 링크가 남음' : '메뉴가 닫힘'];
  if (s.mode === 'restore') notes.push(s.restored ? '열기 버튼에 포커스' : '열기 버튼으로 복귀하지 않음');
  return {defect:s.opened || (s.mode === 'restore' && !s.restored), evidence:notes.join(' · ')};
}
