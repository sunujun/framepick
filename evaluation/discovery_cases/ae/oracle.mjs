// Evaluation only. Expected state is checked against the page after real keyboard input.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    const selected = document.activeElement;
    function unique(selector) {
      const list = document.querySelectorAll(selector);
      if (list.length !== 1) throw Error('Unexpected target count: ' + selector);
      return list[0];
    }
    function visible(el) {
      if (!el || !el.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
      // A wrapped title may have no text under the center of the overall bounding box.
      return [...el.getClientRects()].some(r => r.width > 1 && r.height > 1 &&
        el.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)));
    }
    function assess(node, label) {
      const ok = node === selected && visible(node);
      return {defect: !ok, evidence: label + (ok ? '에 포커스가 도달함' : '에 포커스가 도달하지 않음')};
    }
    switch (key) {
      case 'cabrera-content':
        unique('.promo-bar a');
        return assess(unique('a.skip-link'), '본문 바로가기');
      case 'odo-mobile':
        unique('a[aria-label="Odometer home"]');
        return assess(document.querySelector('summary.site-menu-toggle'), '모바일 메뉴 열기');
      case 'pd-design':
        if (!visible(unique('.design-selector-menu'))) throw Error('Design menu failed to open');
        return assess(unique('.design-selector-option[data-theme="index.html"]'), 'Elegant Frame 옵션');
      case 'remodel-skip':
        unique('.nav-brand-link');
        return assess(document.querySelector('a.skip-link[href="#main-content"]'), '본문 바로가기');
      case 'rowlins-toggle':
        return assess(unique('#fa-ba'), '모바일 메뉴 버튼');
      case 'lee-entry':
        if (!visible(unique('.nav-links.open a[href="index.html"]'))) throw Error('Mobile links failed to open');
        return assess(unique('.nav-links a[href="index.html"]'), '메뉴 첫 항목 首页');
      case 'saung-book': {
        const title = [...document.querySelectorAll('.kutub-title')].filter(e => e.textContent.trim() === 'Sunan ad-Dārimī');
        if (title.length !== 1) throw Error('Missing or ambiguous book title');
        return assess(title[0].closest('.kutub-card'), 'Sunan ad-Dārimī 도서 카드');
      }
      case 'ride-flip':
        return assess(unique('article#front'), '명함 앞면');
      case 'releases-card':
        return assess(unique('#rel-statues'), 'Is It Even Easier? 음반 카드');
      case 'pj-period':
        return assess(unique('.period-tab[data-period="sixmo"]'), '결제 주기 6-Month 탭');
      case 'redline-articles':
        return assess(unique('#blog .blog-card-title a[href$="septic-line-repair-causes-union-county.html"]'), '두 번째 기사 제목');
      case 'boyd-contact':
        return assess(unique('[role="tab"][data-p="mail"]'), 'Contact 탭');
      default:
        throw Error('Unknown keyboard case');
    }
  }, id);
}
