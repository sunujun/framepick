// Ground truth for the frozen filter interactions. No product code or model sees these selectors.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    const all = selector => [...document.querySelectorAll(selector)];
    // Count rendered results across the whole scrollable document. A CSS display
    // declaration can override the hidden attribute, so inspect layout itself.
    const visible = el => el.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
      [...el.getClientRects()].some(r => r.width>0 && r.height>0);
    const shown = selector => all(selector).filter(visible);
    const text = el => el.innerText.replace(/\s+/g,' ').trim().toLowerCase();
    const check = (ok,evidence) => ({defect:!ok,evidence});
    const only = (selector,n,match,label) => {
      const nodes=all(selector);
      if (!nodes.length) throw Error('Missing list: '+selector);
      const rendered=nodes.filter(visible);
      const matching=rendered.filter(match).length;
      return check(rendered.length===n && matching===n,
        label+' 일치 '+matching+'개 · 다른 항목 '+(rendered.length-matching)+'개');
    };
    const query = (selector,expected) => {
      const field = document.querySelector(selector);
      if (field?.value.toLowerCase()!==expected.toLowerCase()) throw Error('Search value not applied');
    };
    switch (key) {
      case 'ar-zyekh':
        return only('#toolsGrid .tool-item .tool-category',5,el=>text(el)==='developer utilities','개발 도구');
      case 'ar-six':
        return only('#grid .fx .cat',17,el=>text(el)==='scroll','스크롤 효과');
      case 'ar-prompt': {
        query('#search-tools','Binder');
        if (!document.querySelector('button.category-btn.active[data-category="typography"]') ||
            all('#tools-grid .tool-card').length!==2) throw Error('Unexpected filter state');
        const cards=shown('#tools-grid .tool-card');
        return check(!cards.length,'Binder 검색과 Typography 필터를 함께 적용한 결과 '+cards.length+'개');
      }
      case 'ar-ycs':
        return only('.pattern-card .card-name',1,el=>text(el)==='usagi psyduck','Usagi Psyduck');
      case 'ar-waffle': {
        const menu=document.querySelector('#sec-omelet-breakfasts');
        if (!menu?.open || !document.querySelector('[data-allergen="Milk"][aria-pressed="true"]')) {
          throw Error('Omelet section or filter not active');
        }
        const cards=shown('#sec-omelet-breakfasts .meal');
        const empty=cards.filter(el=>!text(el)).length;
        return check(cards.length===1 && text(cards[0]).includes('build your own omelet breakfast'),
          '오믈렛 카드 '+cards.length+'개 · 빈 카드 '+empty+'개');
      }
      case 'ar-bmx': {
        query('#dict-search','freecoaster');
        const guides=shown('.pillar-grid .pillar-card h3').map(text);
        const terms=shown('#az-results .t').map(text);
        return check(guides.length===1 && terms.length===1 && guides[0]==='wheels, hubs and axles' && terms[0]==='freecoaster',
          '가이드 '+guides.length+'개 · 사전 항목 '+terms.length+'개');
      }
      case 'ar-spaatz': {
        query('#search','Helium');
        const cards=shown('#search-results .sr-item');
        return check(cards.length===4 && cards.some(el=>/^helium\b/.test(text(el))),'Helium 검색 결과 '+cards.length+'개');
      }
      case 'ar-pilot':
        return only('#blogPostGrid .cp-post-card',8,el=>el.dataset.category==='대출·신용','대출·신용');
      case 'ar-world':
        return only('article.card[data-cat]',3,el=>el.dataset.cat==='정치/외교','정치/외교');
      case 'ar-poza':
        return only('article.article-card[data-category]',1,el=>el.dataset.category==='ai' && text(el).includes('modelu ai'),'AI 기사');
      case 'ar-mortify':
        return only('article.card[data-category]',1,el=>el.dataset.category==='Custom Software' &&
          text(el).includes('building custom software that fits your business'),'Custom Software');
      default: throw Error('Unknown filter test');
    }
  },id);
}
