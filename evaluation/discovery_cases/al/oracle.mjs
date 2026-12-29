// Private paired reference only. The agent receives only the goal and viewport.
const cases = {
  'al-destiny':  ['.nav-toggle', '.mobile-menu', 'restore'],
  'al-cabling':  ['.menu-toggle', '.site-nav', 'open', 'Estimator'],
  'al-repairs':  ['.nav-hamburger', '.nav-drawer', 'last', 'Book a Repair'],
  'al-codigit':  ['#menuBtn', '#mobileMenu', 'close'],
  'al-buffalo':  ['.nav-toggle', '#nav-links', 'first', 'About'],
  'al-mamoor':   ['.nav__hamburger', '.nav__mobile', 'restore'],
  'al-aissatou': ['#menu-toggle', '#nav', 'close'],
  'al-kyeong':   ['#navToggleBtn', '#siteNav', 'restore', 'Contact'],
  'al-ameerah':  ['#menu-btn', '#menu', 'close'],
  'al-travis':   ['.nav-toggle', '#primary-nav', 'restore'],
  'al-lisync':   ['#menuToggle', '#navMobile', 'close', 'Servicios'],
  'al-result':   ['#burger', '#mobileMenu', 'first', 'Школа'],
};

export async function observe(page, id) {
  if (!Object.hasOwn(cases, id)) throw Error('Unknown reference task');
  return page.evaluate(([opener, panel, mode, name]) => {
    const visible = el => {
      if (!el?.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false;
      const r = el.getBoundingClientRect();
      const x = r.x + r.width / 2, y = r.y + r.height / 2;
      return r.width > 0 && r.height > 0 && x >= 0 && x < innerWidth &&
        y >= 0 && y < innerHeight && el.contains(document.elementFromPoint(x,y));
    };
    const button = document.querySelectorAll(opener);
    const elements = document.querySelectorAll(panel);
    if (button.length !== 1 || elements.length !== 1) throw Error('Ambiguous menu reference');
    const active = document.activeElement;
    const links = [...elements[0].querySelectorAll('a[href]')];
    if (!links.length) throw Error('Missing links');
    const named = link => link?.innerText.trim().toLowerCase() === name?.toLowerCase();
    const opened = links.some(visible);
    const local = links.includes(active) && visible(active);
    const focused = local && (!name || named(active));
    const target = links.some(el => visible(el) && named(el));
    const first = local && named(links[0]) && links[0] === active;
    const last = local && named(links.at(-1)) && links.at(-1) === active;
    return {mode, name, opened, local, focused, target, first, last,
            restored:active === button[0] && visible(button[0])};
  }, cases[id]);
}

export async function evaluate(page,id) {
  const s = await observe(page,id);
  if (s.mode === 'open') return {
    defect:!s.target, evidence:s.name + (s.target ? ' 메뉴 링크 표시' : ' 메뉴 링크 미표시'),
  };
  if (s.mode === 'first' || s.mode === 'last') return {
    defect:!s[s.mode],
    evidence:s.name + (s[s.mode] ? ' 메뉴 링크로 포커스 이동' : ' 메뉴 링크로 포커스가 이동하지 않음'),
  };
  const notes = [s.opened ? '메뉴 링크가 남음' : '메뉴가 닫힘'];
  if (s.mode === 'restore') notes.push(s.restored ? '열기 버튼에 포커스' : '열기 버튼으로 복귀하지 않음');
  return {defect:s.opened || (s.mode === 'restore' && !s.restored), evidence:notes.join(' · ')};
}
