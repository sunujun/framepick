export async function evaluate(page, id) {
  if (!['studio-reverse','studio-projects','courses-escape','courses-calendar'].includes(id))
    throw Error('과제 종류를 확인하세요.');
  if (id === 'studio-projects') {
    // Some browsers continue smooth anchor scrolling past the normal action delay.
    await page.waitForFunction(() => {
      const box = document.querySelector('#work .section-head')?.getBoundingClientRect();
      return !!box && box.top >= 0 && box.bottom <= innerHeight;
    }, null, {timeout:1600}).catch(() => {});
  }
  const state = await page.evaluate(studio => {
    const opener = document.querySelector(studio ? '#navBurger' : '.nav-burger');
    const panel = document.querySelector(studio ? '#menu' : 'header .nav-links');
    if (!panel || !opener) throw Error('탐색 메뉴나 여는 버튼을 찾을 수 없습니다.');
    const links = [...panel.querySelectorAll('a[href]')];
    const visible = el => {
      if (!el || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r = el.getBoundingClientRect();
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      return x >= 0 && x < innerWidth && y >= 0 && y < innerHeight &&
             el.contains(document.elementFromPoint(x, y));
    };
    const showing = links.some(visible);
    const returned = opener === document.activeElement;
    const last = links.at(-1);
    const work = visible(document.querySelector('#work .section-head'));
    const calendar = !!document.querySelector('header .nav-links a.active[href="events.html"]') &&
      visible(document.querySelector('h1'));
    return {showing, returned, work, calendar, wrapped:visible(last) && last === document.activeElement};
  },id.startsWith('studio-'));
  const status = state.showing ? '메뉴 링크가 보임' : '메뉴가 닫힘';
  if (id === 'studio-reverse')
    return {defect:!state.wrapped, evidence:status+(state.wrapped?' · 마지막 링크에 초점':' · 마지막 링크에 초점 없음')};
  if (id === 'courses-escape')
    return {defect:state.showing || !state.returned,
      evidence:status + (state.returned?' · 여는 버튼에 초점':' · 여는 버튼에 초점 없음')};
  const destination = id === 'studio-projects' ? state.work : state.calendar;
  return {defect:state.showing || !destination,
    evidence:status + (destination?' · 목적지 제목 확인':' · 목적지 제목 미확인')};
}
