// Focused controls and the currently displayed section are the only inputs.
export async function evaluate(page,id) {
  return page.evaluate(id => {
    const only = selector => {
      const elements = document.querySelectorAll(selector);
      if(elements.length !== 1) throw new Error('Missing or ambiguous element');
      return elements[0];
    };
    const visible = element => {
      if(!element.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r = element.getBoundingClientRect();
      return r.width>1 && r.height>1 &&
        element.contains(document.elementFromPoint(r.left+r.width/2, r.top+r.height/2));
    };
    const writing = only('.sidebar #nav-writing');
    const email = only('.sidebar a[href^="mailto:"]');
    const about = only('#section-about.active');
    if(!visible(writing) || !visible(email) || !about.checkVisibility())
      throw new Error('The expected desktop page is not displayed');
    const focus = document.activeElement;
    if(id === 'specimen-writing') {
      if(focus === writing) return {defect:false,evidence:'사이드바의 Writing 링크에 포커스가 도달함'};
      return {defect:true,evidence:writing.tabIndex < 0 ?
        'Writing은 화면에 있지만 탭 순서에서 빠져 포커스를 받지 못함' :
        '세 번째 포커스가 Writing 링크 이외의 요소에 도달함'};
    }
    if(id === 'specimen-email') {
      const hit = focus === email;
      return {defect:!hit,evidence:hit ? '역방향 이동으로 사이드바 Email 링크에 도달함' :
        '역방향 이동 시 사이드바 Email 링크에서 포커스를 확인하지 못함'};
    }
    throw new Error('Unknown check');
  }, id);
}
