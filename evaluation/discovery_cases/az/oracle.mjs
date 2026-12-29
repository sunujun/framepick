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
      case 'az-explorer': {
        query('#f-search','MissingPlayer');
        const rows=shown('#explorer-tbody tr').map(text);
        const empty=rows.length===1 && rows[0]==='no players match these filters.';
        return check(empty,'선수 표의 행 '+rows.length+'개 · 빈 결과 안내 '+(empty?'표시':'없음'));
      }
      case 'az-writing':
        return only('.cd-card',5,e=>e.dataset.cat==='Poetry','시 작품');
      case 'az-footwear':
        return only('.product-card',2,e=>/\bfootwear\b/i.test(text(e)),'신발');
      case 'az-resources': {
        query('#search-input','Prompt Injection');
        const tabs=shown('#search-results .search-result-tab').map(text);
        return check(tabs.length===2 && tabs.every(v=>v==='agentic ai'),
          '검색 결과 '+tabs.length+'개 · 분류 표기 '+(tabs.join(' / ')||'없음'));
      }
      case 'az-portfolio': {
        const cards=shown('.work-card');
        const more=shown('#work-load-more').length;
        return check(cards.length===3 && cards.every(e=>e.dataset.category==='website') && !more,
          '작품 '+cards.length+'개 · 더 보기 '+(more?'표시':'숨김'));
      }
      case 'az-seoul':
        return only('article.card[data-category]',2,e=>e.dataset.category==='food','식품 카드');
      case 'az-topics': {
        const tabs=shown('.cat-btn');
        const posts=shown('.post-card');
        return check(tabs.length===10 && posts.length===3 && posts.every(e=>e.dataset.category==='slots'),
          '분류 버튼 '+tabs.length+'개 · 표시된 글 '+posts.length+'개');
      }
      case 'az-tools':
        query('#heroSearch','Word Counter');
        return only('.tool-card',1,e=>text(e).startsWith('word counter'),'Word Counter 검색 결과');
      case 'az-guides':
        query('#q','Mastery');
        return only('a.card[data-c]',1,e=>text(e).includes('api mastery track'),'API Mastery Track');
      case 'az-fabrics': {
        const titles=shown('.fabric-grid .fabric-card h3').map(text);
        return check(titles.length===2 && titles.includes('premium linen') && titles.includes('linen–cotton blend'),
          '원단 '+titles.length+'종 · '+titles.join(', '));
      }
      case 'az-batteries':
        return only('article.prod',2,e=>e.dataset.cat==='bat' && text(e).includes('batteries'),'배터리 제품');
      default: throw Error('Unknown test: '+key);
    }
  },id);
}
