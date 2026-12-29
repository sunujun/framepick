// Independent DOM assertions. No source paths or version ids enter the browser.
export async function evaluate(page,id) {
  return page.evaluate(id => {
    const focus = document.activeElement;
    function visible(el) {
      if (!el || !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r=el.getBoundingClientRect();
      return r.width>1 && r.height>1 && el.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
    }
    function only(selector) {
      const elements = document.querySelectorAll(selector);
      if (elements.length!==1) throw new Error('Missing or ambiguous target');
      return elements[0];
    }
    function assess(el,label) {
      const hit = focus === el && visible(el);
      return {defect:!hit,evidence:hit ? label+'에 포커스가 보임' : label+'에 포커스가 도달하지 않음'};
    }
    if (id==='flyrank-call') {
      const card=only('#contact .social-box[onclick*="booking-modal"]');
      if (!card.textContent.includes('Schedule Call')) throw new Error('Unexpected contact item');
      return assess(card,'문의 영역의 통화 예약 항목');
    }
    if (id==='flyrank-email')
      return assess(only('#contact form input[type="email"]'),'문의 양식 이메일 입력란');
    if (id==='volk-bypass') {
      only('main');
      const shortcut=document.querySelector('a[href="#main-content"]');
      if (!shortcut || !document.querySelector('main#main-content'))
        return {defect:true,evidence:'첫 포커스에서 본문으로 건너뛸 수 있는 바로가기가 없음'};
      return assess(shortcut,'본문 바로가기');
    }
    if (id==='volk-math')
      return assess(only('.community-link-row a[href*="LibertyMathClub"]'),'커뮤니티의 수학 동아리 링크');
    throw new Error('Unexpected task');
  },id);
}
