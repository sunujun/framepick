// Reference-only assertions. A missing fixture or a failed prerequisite is not a reproduced defect.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    function one(sel) {
      const found = document.querySelectorAll(sel);
      if (found.length !== 1) throw Error('Missing or ambiguous control ' + sel);
      return found[0];
    }
    function expectValue(sel, expected) {
      const field = one(sel);
      if (field.value !== expected) throw Error('Input did not persist in ' + sel);
      return field;
    }
    const shown = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
      Array.from(el.getClientRects()).some(b => b.width > 0 && b.height > 0);
    const missing = el => el.willValidate && el.validity.valueMissing &&
      !el.validity.valid && Boolean(el.validationMessage);
    const result = (ok, yes, no) => ({defect:!ok, evidence:ok ? yes : no});
    switch(key) {
      case 'pelvic-email': {
        const email = expectValue('#f-email','qa.invalid');
        if (!email.validity.typeMismatch) throw Error('Expected a malformed email');
        const success = shown(one('#form-success'));
        return result(!success && email === document.activeElement && shown(email),
          '이메일 입력란으로 포커스가 돌아왔고 성공 안내가 보이지 않음',
          success ? '잘못된 이메일로 문의 성공 안내가 표시됨' : '잘못된 이메일로 포커스가 돌아오지 않음');
      }
      case 'kipu-message': {
        expectValue('#contact-name','QA');
        expectValue('#contact-lastname','Review');
        expectValue('#contact-email','q@example.invalid');
        return result(missing(expectValue('#contact-message','')),
          '지운 문의 내용을 필수값 누락으로 인식함','내용을 지워도 필수값 누락으로 인식하지 않음');
      }
      case 'grist-feedback': {
        expectValue('#bottom-feedback-name','QA');
        expectValue('#bottom-feedback-message','');
        const msg = one('#bottom-feedback-message-error');
        return result(shown(msg) && msg.innerText.includes('Please enter a message'),
          '메시지 입력 안내가 폼에 보임','메시지 입력 안내가 폼에 보이지 않음');
      }
      case 'mondays-service':
        return result(missing(expectValue('#contact-service','')),
          '서비스를 다시 비우자 필수값 누락으로 인식함','서비스를 다시 비워도 필수값 누락으로 인식하지 않음');
      case 'cheko-title': {
        if (location.pathname === '/lists.html') {
          expectValue('#list-name-input','');
          return {defect:true, evidence:'빈 제목이 저장되어 목록 편집 화면으로 이동함'};
        }
        if (location.pathname !== '/') throw Error('Unexpected destination');
        const title = expectValue('#new-title','');
        return result(missing(title) && title === document.activeElement,
          '홈 화면의 빈 제목 입력란에 포커스를 두고 생성을 차단함','빈 제목의 입력 오류 또는 포커스가 누락됨');
      }
      case 'lotngo-phone': {
        const phone = expectValue('#waitlist-phone','abc');
        const style = getComputedStyle(phone);
        const [r,g,b] = style.outlineColor.match(/\d+/g).map(Number);
        const red = shown(phone) && !['none','hidden'].includes(style.outlineStyle) &&
          parseFloat(style.outlineWidth)>0 && r > Math.max(g,b) + 40;
        return result(red, '전화번호에 빨간 오류 테두리가 표시됨','잘못된 전화번호에 빨간 오류 테두리가 없음');
      }
      case 'mysen-category': {
        const category = one('#select-income-category');
        const preserved = one('#input-description').value === 'Review' &&
          one('#input-amount').value === '5' && one('#select-type-transaction').value === 'income';
        return result(preserved && missing(category) && document.activeElement === category,
          '입력한 값을 유지한 채 누락된 수입 분류로 포커스가 옮겨짐',
          preserved ? '누락된 분류가 표시되지 않거나 포커스가 옮겨지지 않음' : '수입 분류가 비어 있는데 입력값이 초기화됨');
      }
      case 'dory-consent': {
        expectValue('#role','Tenant');
        expectValue('#first-name','QA');
        expectValue('#last-name','Review');
        expectValue('#email','qa@example.invalid');
        const consent = one('#tcpa-consent');
        if (consent.checked || !consent.form) throw Error('Expected unchecked consent in form');
        return result(consent.validity.valid && !consent.validationMessage && consent.form.matches(':valid'),
          '전화와 문자 수신에 동의하지 않아도 폼 유효성 검사를 통과함','수신 미동의 시 브라우저에서 입력을 유효하지 않은 것으로 판단함');
      }
      case 'tohfet-description': {
        expectValue('#c-msg','Renovate');
        const msg = one('.field.full .field-error');
        return result(shown(msg) && msg.innerText.includes('a little more detail about your project'),
          '짧은 공사 설명 아래에 구체적인 내용 추가를 요청함','짧은 공사 설명 아래에 안내가 보이지 않음');
      }
      case 'words-topic': {
        const topic = expectValue('#title-input','   ');
        const msg = one('#status-message');
        const ready = shown(one('#teacher-ready-card'));
        return result(shown(msg) && msg.innerText.includes('Escriu un tema') && !ready && document.activeElement === topic,
          '주제 입력을 요청하고 해당 칸에 포커스를 돌려 생성을 막음',
          ready ? '공백만 입력한 주제로 낱말 찾기 활동을 생성함' : '주제 누락 안내 또는 포커스가 누락됨');
      }
      default: throw Error('Unknown form case ' + key);
    }
  },id);
}
