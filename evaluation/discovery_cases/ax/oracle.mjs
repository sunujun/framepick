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
      case 'learning-modules': {
        const modules = texts('#module-overview .module-card h3');
        return check(modules.includes('Modul 1: Agile Fundamentals') && modules.includes('Modul 2: Agile Facilitation'),
          '모듈 목록에서 첫 두 강의 제목 확인', '모듈 목록에 첫 두 강의가 표시되지 않음', ['modul1.json','modul2.json']);
      }
      case 'savory-options': {
        if (!has('.meal-options .subheading', 'Savory Breakfast Options')) throw Error('Meal selection mismatch');
        return check(find('.meal-items input[type="button"]').some(el => el.value === 'English Breakfast'),
          '아침 메뉴에 English Breakfast 버튼 표시', '선택한 음식 목록에 English Breakfast 버튼 없음', ['dishes.json']);
      }
      case 'court-language':
        return check(has('.hero h1','Tennis Club Pazardzhik') && has('a[data-i18n="nav.courts"]','Courts'),
          '영어 제목과 Courts 링크 표시', '영어 제목 또는 Courts 링크 없음', ['lang/en.json']);
      case 'pool-slots': {
        if (document.querySelector('#day-filter')?.value !== 'Lundi') throw Error('Day filter mismatch');
        const slot = find('#slots-body tr').some(row => {
          const cells = [...row.cells].map(el => normalize(el.innerText));
          return cells[0] === 'Piscine Sylvie-Bernier' && cells[1] === 'Lundi' && cells.includes('6 h 30 à 8 h 30');
        });
        return check(slot, '월요일 수영장과 오전 6시 30분 시간대가 같은 행에 표시',
          '월요일 수영장 시간대가 목록에 없음', ['piscines.json']);
      }
      case 'hot-menu':
        return check(has('.menu-card .item-name','Cà Phê Đen'),
          '따뜻한 음료 목록에 Cà Phê Đen 표시', '따뜻한 음료 목록에 Cà Phê Đen 없음', ['menu.json']);
      case 'snippet-editor': {
        const editor = find('#editor')[0];
        const snippet = texts('#snippet-bar button').some(value => /^vortex$/i.test(value));
        return check(snippet && editor?.value.startsWith('// Vortex') && editor.value.length > 100,
          '목록의 Vortex 항목과 편집기의 기본 예제 확인', 'Vortex 항목 또는 편집기 예제가 없음',
          ['web/snippets/index.json','web/snippets/vortex.js']);
      }
      case 'startup-view': {
        const ready = !find('#root .loading').length && find('#lf input[name="u"]').length === 1
          && find('#lf input[type="password"]').length === 1 && has('#lf button','Sign in');
        return check(ready, '초기 로딩이 끝나고 로그인 폼 표시', '초기 로딩 화면에서 로그인 폼으로 전환되지 않음');
      }
      case 'offer-missing': {
        const target = find('#offer-form #f-name')[0];
        if (!target || target.value) throw Error('Expected an empty Name input');
        return check(document.activeElement === target, '빈 이름 필드에 포커스 이동', '빈 이름 필드에 포커스가 없음');
      }
      case 'title-removed': {
        if (document.querySelector('#name')?.value !== 'Tester' || document.querySelector('#title')?.value !== '')
          throw Error('Unexpected form values');
        const button = find('#generate-btn')[0];
        if (!button) throw Error('Generate Portfolio is missing');
        return check(button.disabled, '직무명 삭제 후 생성 버튼 비활성화', '직무명이 비어도 생성 버튼 활성화');
      }
      case 'player-reset': {
        const options = texts('dialog[open] button');
        return check(has('.players-num','1 Player') && options.includes('1 Player') && options.includes('2 Players'),
          '인원 수가 초기화되고 1인·2인 선택이 다시 표시됨', '기존 인원 수가 유지되거나 선택창이 뜨지 않음');
      }
      case 'watch-reset': {
        const cleared = ['hour','minute','second','millisecond'].every(cls => has('.time .' + cls,'0'));
        return check(cleared && has('button.restart','RESTART'),
          '시간 필드 네 개가 모두 0이고 가운데 버튼은 RESTART', '시간과 버튼 상태가 함께 초기화되지 않음');
      }
      default: throw Error('Unknown functional case');
    }
  }, id);
  if (result.network !== undefined) assert.equal(result.pass, result.network, id + ' network/DOM mismatch');
  return {defect: !result.pass, evidence: result.evidence};
}
