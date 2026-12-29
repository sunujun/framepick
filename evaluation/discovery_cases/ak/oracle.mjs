// Independent reference assertions against the DOM after the specified key sequence.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    const one = (selector, text = '') => {
      const nodes = [...document.querySelectorAll(selector)].filter(el => el.textContent.includes(text));
      if (nodes.length !== 1) throw Error('Missing or ambiguous reference element '+selector);
      return nodes[0];
    };
    const focus = (el, label) => {
      const active = el && document.activeElement === el &&
        el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
        [...el.getClientRects()].some(b => b.width > 1 && b.height > 1 &&
          el.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2)));
      return {defect:!active, evidence:label + (active ? '에 포커스가 도달함' : '에 포커스가 도달하지 않음')};
    };
    const skip = (href, text) => {
      const selector = 'a[href="' + href + '"]';
      const el = document.querySelector(selector);
      if (!el && !document.activeElement.matches('a[href],input')) throw Error('Expected a navigation or form control');
      if (el && !document.querySelector(href)) throw Error('Missing destination');
      return focus(el && one(selector, text), text);
    };
    switch (key) {
      case 'sb-main':
      case 'jq-main':
        return skip('#main-content', 'Skip to main content');
      case 'meeting-main':
        return skip('#app', 'تخطَّ إلى المحتوى');
      case 'bs-content':
        return skip('#main', 'Skip to content');
      case 'ninefold-core':
        return focus(one('#ninefoldRing .ring-core', 'Ake'), 'Ninefold 가운데 Ake 버튼');
      case 'yoga-stretch':
        return focus(one('#ecran-accueil [role=tablist] [data-section=etirement]', 'Stretching'), 'Stretching 탭');
      case 'dgs-import':
        return focus(one('#json-drop-zone', 'Foundry VTT'), '캐릭터 JSON 파일 가져오기 영역');
      case 'classroom-mute':
        return focus(one('#app .topbar-right #muteBtn'), '교실 상단 음소거 버튼');
      case 'ledger-cover':
        return focus(one('#cover-view .chapter-card[data-target=view-c1]', 'The Broken Pact'), '첫 장 The Broken Pact 카드');
      case 'motiv-new': {
        const el = one('.sectiontitle .g[onclick="openAddTaskSheet()"]', '+ Új');
        if (!el.parentElement.textContent.includes('Feladatok')) throw Error('Unexpected tasks section');
        return focus(el, 'Feladatok의 + Új 버튼');
      }
      case 'rhw-main':
        if (one('.nav-toggle[aria-label="Open menu"]').getAttribute('aria-expanded') !== 'false') throw Error('Expected closed menu');
        return focus(one('main .hero-cta a[href="booking.html"]', 'Book a consultation'), '첫 화면의 상담 예약 링크');
      case 'neo-primary':
        return focus(one('.hero__actions a.button--primary', 'Book your evaluation call'), '첫 화면의 평가 예약 링크');
      default:
        throw Error('Unknown keyboard case');
    }
  }, id);
}
