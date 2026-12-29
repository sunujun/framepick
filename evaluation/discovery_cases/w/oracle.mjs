// Read the page only. No URL, version or model result enters the assertion.
export async function evaluate(page, id) {
  return page.evaluate(id => {
    const focus = document.activeElement;
    const only = selector => {
      const all = document.querySelectorAll(selector);
      if (all.length !== 1) throw new Error('Incomplete or ambiguous document');
      return all[0];
    };
    const visible = el => {
      if (!el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r=el.getBoundingClientRect();
      return r.width>1 && r.height>1 &&
        el.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
    };
    function result(el, label, detail) {
      const hit = focus===el && visible(el);
      return {defect:!hit, evidence:hit ? label+'에 포커스가 보임' : detail || label+'에 포커스가 보이지 않음'};
    }
    if (id==='ascend-quote') {
      const menu=only('#navMenu');
      if (only('#navToggle').getAttribute('aria-expanded')!=='false') throw new Error('Unexpected open drawer');
      return result(only('#hero a[href="#contact"]'),'본문의 무료 견적 링크',
        menu.contains(focus)?'닫힌 메뉴 안의 링크에 포커스가 들어감':null);
    }
    if (id==='ascend-area')
      return result(only('footer a[href$="roofing-ipswich.html"]'),'하단 입스위치 서비스 지역 링크');
    if (id==='notch-download')
      return result(only('#heroDl'),'본문의 다운로드 링크',
        focus===only('#toTop') && !visible(focus)?'화면에 보이지 않는 맨 위로 버튼에 포커스가 들어감':null);
    if (id==='notch-menu') return result(only('#menuBtn'),'모바일 메뉴 버튼');
    throw new Error('Unknown case');
  },id);
}
