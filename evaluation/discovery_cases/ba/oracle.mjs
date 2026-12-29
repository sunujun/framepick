// Held-out destination checks. Only the observed UI decides the label.
// Where the goal depends on a JSON resource, independently check the network trace.
import assert from 'node:assert/strict';

export async function evaluate(page, id) {
  const result = await page.evaluate(id => {
    const visible = el => !!el && el.checkVisibility({opacityProperty:true,visibilityProperty:true})
      && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0;
    const find = selector => [...document.querySelectorAll(selector)].filter(visible);
    const normalize = value => value.replace(/\s+/gu, ' ').trim();
    const texts = selector => find(selector).map(el => normalize(el.innerText));
    const has = (selector, text) => texts(selector).includes(text);
    const requests = performance.getEntriesByType('resource').filter(r => r.initiatorType === 'fetch');
    const loaded = path => requests.some(r => {
      const u = new URL(r.name);
      return u.origin === location.origin && u.pathname.endsWith('/' + path) && r.responseStatus === 200;
    });
    const check = (pass, yes, no, files) => ({
      pass: Boolean(pass), evidence: pass ? yes : no, network: files?.every(loaded)
    });
    switch (id) {
      case 'busan-stores':
        return check(has('#stores-list .store-item__name','미슐당 대연본점'),
          '부산 매장 목록에 대연본점 표시', '부산 매장 목록에서 대연본점 누락', ['static/data/stores.json']);
      case 'exam-topics':
        return check(texts('#app .section-title').some(v => v.includes('TOP 20'))
          && texts('#app .top-list .top-seg-title').some(v => v.includes('特徵工程 Feature Engineering')),
          '상위 20개 주제에 특성 공학 표시', '상위 주제 목록에서 특성 공학 누락', ['exam_emphasis_s3.json']);
      case 'repository-lookup':
        if (find('#search')[0]?.value !== 'microsoft') throw Error('Query mismatch');
        return check(has('#repo-grid .repo-name','microsoft/PowerToys'),
          '검색 결과에 microsoft/PowerToys 표시', '검색 결과에 microsoft/PowerToys 없음', ['data/repos.json']);
      case 'match-centre':
        return check(has('#tournamentName','MINDTICKLE FIFA CHAMPIONSHIP 2026')
          && has('#tournamentSubtitle','Group Stage – Knockouts – Final'),
          '대회명과 경기 단계 표시', '대회명과 경기 단계가 채워지지 않음', ['data.json']);
      case 'study-progress':
        return check(has('#stRemain','329') && has('#stMastered','9'),
          '복습 329개와 완료 9개 표시', '복습과 완료 수치가 로드되지 않음', ['initial_data.json']);
      case 'core-skills':
        return check(has('.skills-grid .card__title','SQL') && has('.skills-grid .card__title','Pandas'),
          '기술 목록에 SQL과 Pandas 표시', '기술 목록에 SQL과 Pandas 없음', ['data/skills.json']);
      case 'spectrum-intro':
        return check(!find('#preloader').length && has('h1.hero-title','SPECTRUM'),
          '로딩 화면이 사라지고 SPECTRUM 제목 표시', '학교 소개 화면에 로딩 레이어가 남아 있음');
      case 'collection-intro':
        return check(!find('#pre').length && has('h1#htitle','The Crime Is Within'),
          '로딩 화면이 사라지고 상품 제목 표시', '상품 화면에서 로딩 레이어가 사라지지 않음');
      case 'shop-upgrades':
        return check(find('#shop h3').some(h => normalize(h.innerText) === 'Curseur'
          && normalize(h.parentElement.querySelector('.cookieCost')?.innerText ?? '') === '15 cookies'),
          '상점에서 Curseur의 15 cookies 가격 확인', 'Curseur와 가격이 표시되지 않음', ['shop.json']);
      case 'property-broker':
        return check(texts('#broker-contact-container').some(v => v.includes('Pace Properties')),
          '선택 매물에 Pace Properties 표시', '선택 매물의 중개 업체 정보 누락', ['brokers.json']);
      case 'paused-reset':
        if (!find('#stopwatch-play-icon').length || has('#stopwatch-display','0:00')) throw Error('Pause mismatch');
        return check(find('#reset-stopwatch[aria-label="Reiniciar cronómetro"]').length === 1,
          '일시 정지 후 초기화 버튼 표시', '일시 정지 후 초기화 버튼 사라짐');
      default: throw Error('Unknown functional case');
    }
  }, id);
  if (result.network !== undefined) assert.equal(result.pass, result.network, id + ' network/DOM mismatch');
  return {defect: !result.pass, evidence: result.evidence};
}
