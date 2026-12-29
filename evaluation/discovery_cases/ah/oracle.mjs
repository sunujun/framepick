// Reference-only checks. No agent output or version information is used.
export async function evaluate(page,id) {
  return page.evaluate(key=>{
    const one=(selector,text='')=>{
      const els=[...document.querySelectorAll(selector)].filter(e=>e.textContent.includes(text));
      if(els.length!==1) throw Error('Missing or ambiguous expected content '+selector);
      return els[0];
    };
    const focus=(el,label)=>{
      const active=el && document.activeElement===el &&
        el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
        [...el.getClientRects()].some(r=>r.width>1 && r.height>1 &&
          el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2)));
      return {defect:!active,evidence:label+(active?'에 포커스가 도달함':'에 포커스가 도달하지 않음')};
    };
    const skip=(selector,label)=>{
      one('body');
      const el=document.querySelector(selector);
      if(!el && (!document.activeElement || document.activeElement.tagName!=='A')) throw Error('No header links');
      if(el && !document.getElementById(el.hash.slice(1))) throw Error('Missing skip link target');
      return focus(el,label);
    };
    switch(key){
      case 'aventra-main':
        return skip('a.skip-link[href="#main"]','Skip to main content');
      case 'kcg-content':
        return skip('a.skip[href="#main"]','İçeriğe geç');
      case 'givegrow-logo':
        return focus(one('a.nlogo[href="#inicio"]'),'Give&Grow 로고');
      case 'umliva-jump':
        return skip('a.skip-link[href="#main-content"]','Zum Inhalt springen');
      case 'santhosh-skip':
        return skip('a.skip-link[href="#about"]','Skip to content');
      case 'ousl-upload':
        return focus(one('#uploadZone'),'과목 목록 업로드 영역');
      case 'inova-question':
        return focus(one('#faq .faq-question','O que é o InovaShot e como ele funciona?'),'첫 FAQ 질문');
      case 'chami-filter':
        return focus(one('#photo-tag-filter .ef-chip','Sky'),'Sky 필터');
      case 'arch-simplicity':
        return focus(one('[data-phil-tile]','Simplicity'),'Simplicity 카드');
      case 'sve-contact':
        if(one('.menu-button').getAttribute('aria-expanded')!=='false') throw Error('Expected closed menu');
        return focus(one('.hero-actions a','Написать в Telegram'),'Telegram 문의 링크');
      case 'homerun-plans':
        return focus(one('#ptab-btn-plans','Skill Plans'),'Skill Plans 탭');
      case 'axisrow-footer':
        if(one('#fx-toggle').getAttribute('aria-expanded')!=='false') throw Error('Expected closed effects panel');
        return focus(one('a[data-i18n="footer.effectsLink"]','Demoscene Classics'),'Demoscene Classics 링크');
      default:
        throw Error('Unknown focus case');
    }
  },id);
}
