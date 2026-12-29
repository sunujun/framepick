// Predicates depend on observed document state only.
export async function evaluate(page, id) {
  return page.evaluate(id => {
    const focused = document.activeElement;
    const visible = el => {
      if (!el || !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false;
      const r = el.getBoundingClientRect();
      return r.width > 1 && r.height > 1 &&
        el.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2));
    };
    if (!focused || !document.querySelector('header .brand') || !document.querySelector('footer'))
      throw new Error('Missing homepage');
    if (id === 'talon-bypass') {
      const shortcut = document.querySelector('a[href="#main"]');
      const works = shortcut === focused && visible(shortcut) && !!document.querySelector('main#main');
      return {defect:!works, evidence:works ? '첫 포커스에 본문으로 연결된 바로가기 링크가 보임' :
        focused.matches('header .brand') ? '첫 포커스가 본문 바로가기 없이 상단 회사 링크로 이동' : '첫 포커스에 활성 본문 바로가기가 없음'};
    }
    if (id === 'talon-call') {
      const link = document.querySelector('footer a[href^="tel:"]');
      if (!link) throw new Error('Missing footer contact');
      const works = link === focused && visible(link);
      return {defect:!works, evidence:works ? '화면에 보이는 하단 전화 링크로 포커스 이동' : '하단 전화 링크에 포커스가 보이지 않음'};
    }
    throw new Error('Unknown task');
  },id);
}
