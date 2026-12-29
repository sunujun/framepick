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
      case 'aw-pictogram':
        query('#q','Kampanya');
        return only('#grid li.card .name',1,e=>text(e)==='kampanya','Kampanya');
      case 'aw-studio':
        return only('#colora-gallery .colora-card',7,e=>e.dataset.category==='animali','동물 도안');
      case 'aw-insider': {
        query('#search-input','IPWR');
        if (!document.querySelector('.btn-range.active[data-range="7"]'))
          throw Error('7D filter not selected');
        const count=shown('#trades-table tbody tr').length;
        const empty=shown('#no-results p').some(e=>text(e)==='no trades match your filters.');
        return check(!count && empty,'거래 '+count+'건 · 빈 결과 안내 '+(empty?'있음':'없음'));
      }
      case 'aw-gevix': {
        const cards=shown('.post,.featured');
        const titles=cards.map(e=>text(e.querySelector('h2,h3')));
        const expected=['react native in 2026: when we still go native','thirty days after launch: what breaks'];
        const hits=expected.filter(t=>titles.includes(t)).length;
        return check(hits===2 && titles.length===2,'전체 '+titles.length+'건 · 엔지니어링 기사 '+hits+'건');
      }
      case 'aw-architecture': {
        const category=shown('#lightbox.open #lb-category')[0];
        const heading=shown('#lightbox.open #lb-title')[0];
        if (!category || !heading || !text(heading)) throw Error('No project opened');
        return check(text(category)==='exterior architecture','이전 작품 분류 · '+text(category));
      }
      case 'aw-store':
        return only('#products-grid .prod-card .prod-cat-label',4,e=>text(e)==='design subscription','디자인 구독 상품');
      case 'aw-parks': {
        const headers=shown('.gear-category h2').map(text);
        const rod=shown('.gear-category h3').some(e=>text(e)==='fishing rod & reel');
        return check(headers.length===1 && headers[0]==='fishing' && rod,
          '장비 분류 '+(headers.join(', ')||'없음')+' · 낚싯대 '+(rod?'있음':'없음'));
      }
      case 'aw-hy':
        return only('#workGrid .project',4,e=>e.dataset.cat==='agent-apps','에이전트 응용 프로그램');
      case 'aw-projects':
        query('#card-search','chess');
        return only('article[data-tag] h3',1,e=>text(e)==='async 3d chess','Async 3D Chess');
      case 'aw-wind':
        return only('.work-card',3,e=>e.dataset.cat==='demo','데모 프로젝트');
      case 'aw-puzzles': {
        const products=shown('.feed .launch').map(text);
        const hits=['shape recall','shape rush','bubble bauble'].filter(t=>products.some(x=>x.startsWith(t))).length;
        return check(hits===3 && products.length===3, '목록 '+products.length+'개 · 퍼즐 게임 '+hits+'개');
      }
      default: throw Error('Unknown test: '+key);
    }
  },id);
}
