// Independent browser assertions for the frozen reference paths. No project labels enter Framepick.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    function one(selector, text = '') {
      const nodes = Array.from(document.querySelectorAll(selector)).filter(el => el.textContent.includes(text));
      if (nodes.length !== 1) throw Error('Missing or ambiguous reference element ' + selector);
      return nodes[0];
    }
    function focus(el, label) {
      if (el !== document.activeElement) return {defect:true, evidence:label + '에 포커스가 도달하지 않음'};
      const visible = el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
        Array.from(el.getClientRects()).some(b => b.width > 1 && b.height > 1 &&
          el.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2)));
      return {defect:!visible, evidence:label + (visible ? '에 포커스가 보임' : '에 포커스가 있으나 요소가 가려짐')};
    }
    function skip(href, title) {
      const selector = 'a[href="' + href + '"]';
      if (!document.querySelector(selector)) {
        if (!document.activeElement.matches('a[href],button')) throw Error('Expected first header control');
        return {defect:true, evidence:title + ' 바로가기 링크가 없음'};
      }
      one('main' + href);
      return focus(one(selector, title), title);
    }
    switch (key) {
      case 'destinara-quiz':
        return focus(one('#quiz .quiz-question.active[data-q="1"] .quiz-option[data-value="relaxation"]',
          'Relaxing on a beautiful beach'), '여행 성향 퀴즈 첫 질문의 해변 선택지');
      case 'cas-tool':
        one('body.mobile-mode #mode-toggle', 'Desktop Mode');
        return focus(one('#app-grid .app-card', 'Calculator'), '앱 모드의 Calculator 카드');
      case 'klaveri-game':
        return focus(one('.games-grid .game-card', 'Klaviatuuri Kangelane'), '첫 게임 카드 자체');
      case 'obelisk-changelog':
        one('#changelog-modal.open h2', 'Changelog');
        return focus(one('#changelog-modal.open button.modal-close'), '변경 기록 창의 닫기 버튼');
      case 'percentage-display':
        return focus(one('#main-calc-display', '0'), '계산 결과가 0인 표시 영역');
      case 'tungston-rating':
        one('#feedback-stars[role="radiogroup"] [aria-checked="true"]');
        return focus(one('#feedback-stars [role="radio"][data-rating="2"]'), '별점 그룹의 2점 버튼');
      case 'koda-visibility':
        return skip('#top', 'Saltar al contenido principal');
      case 'curieux-main':
        return skip('#main-content', 'Aller au contenu principal');
      case 'shop-main':
        return skip('#main-content', 'メインコンテンツへスキップ');
      case 'moonlight-main':
        return skip('#main-content', 'Skip to content');
      case 'invest-main':
        return skip('#main-content', 'Saltar al contenido');
      case 'bohdan-main':
        return skip('#inhalt', 'Zum Inhalt springen');
      default:
        throw Error('Unknown keyboard case');
    }
  }, id);
}
