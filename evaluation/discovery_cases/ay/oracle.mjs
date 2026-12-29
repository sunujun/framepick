// Independent browser observations. Missing controls and incomplete interactions fail the run.
export async function evaluate(page,id) {
  return page.evaluate(key => {
    function check(condition,message) {
      if (!condition) throw Error(key + ' / ' + message);
    }
    function one(sel) {
      const nodes = document.querySelectorAll(sel);
      check(nodes.length===1, 'Missing or ambiguous control ' + sel);
      return nodes[0];
    }
    function value(sel, expected) {
      const node=one(sel);
      check(node.value===expected,'Unexpected input value at ' + sel);
      return node;
    }
    const shown = node => Boolean(node && node.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
      Array.from(node.getClientRects()).some(r=>r.width>0 && r.height>0));
    const result = (pass,yes,no) => ({defect:!pass,evidence:pass?yes:no});
    switch (key) {
      case 'kasalo-short-name': {
        const field=value('#name','Li');
        check(document.activeElement!==field,'Name did not blur');
        const error=one('#nameError');
        return result(!shown(error) && field.validity.valid && !field.classList.contains('error'),
          'Li 입력 후 이름 오류가 없습니다.','Li에 이름 길이 오류가 표시됩니다.');
      }
      case 'manay-inline-email': {
        value('#name','Review');
        const mail=value('#email','qa.invalid');
        check(mail.validity.typeMismatch,'Malformed email not entered');
        const msg=document.querySelector('#email-error');
        return result(shown(msg) && /valid email address/i.test(msg.textContent),
          '이메일 칸 옆에 올바른 주소를 요청하는 문구가 표시됩니다.','이메일 칸 옆에 오류 문구가 없습니다.');
      }
      case 'rpm-quote-contact': {
        value('#full-name','Review');
        value('#email','qa@example.invalid');
        value('#product','Chia Seeds');
        value('#quantity','50 MT');
        const company=one('#company'),country=one('#country');
        return result(document.activeElement===company &&
          [company,country].every(el=>shown(el)&&el.required&&el.validity.valueMissing),
          '회사명에 포커스가 있으며 두 항목 모두 필수로 표시됩니다.','회사명과 국가가 숨겨져 있고 입력 순서에서 누락됩니다.');
      }
      case 'firnas-optional-org': {
        value('#contact-name','QA');
        const org=value('#contact-org','');
        check(shown(org) && document.activeElement!==org,'Organization must be visible and blurred');
        return result(org.validity.valid && !org.required,
          '소속이 비어 있어도 해당 항목은 유효합니다.','빈 소속을 필수 항목 누락으로 처리합니다.');
      }
      case 'josmian-consent': {
        value('.contact-form-home input[placeholder="Name"]','Review');
        value('.contact-form-home input[placeholder="Email Address"]','qa@example.invalid');
        value('.contact-form-home input[placeholder="Subject"]','Review');
        value('.contact-form-home textarea','Question');
        const box=one('.contact-form-home input[type=checkbox]');
        check(shown(box) && !box.checked,'Consent must be unchecked');
        return result(box.validity.valueMissing && box.form.matches(':invalid'),
          '동의를 취소하자 체크박스와 양식 모두 유효하지 않습니다.','동의가 없어도 양식이 유효합니다.');
      }
      case 'muntin-service-choice': {
        value('#f-name','Review');
        value('#f-email','qa@example.invalid');
        value('#f-goals','Question');
        const options=[...document.querySelectorAll('input[name=services]')];
        check(options.length>0 && !options.some(o=>o.checked),'Service choices must remain unchecked');
        const message=document.querySelector('#f-services-error');
        return result(shown(message) && /select at least one option/i.test(message.textContent),
          '서비스 선택지 옆에 하나 이상 선택하라는 안내가 표시됩니다.','선택하지 않은 서비스 항목 옆에 오류 안내가 없습니다.');
      }
      case 'levent-email-domain': {
        value('#f-name','Review');
        value('#f-message','Question');
        const email=value('#f-email','qa@example');
        const message=email.parentElement.querySelector('.field-error');
        return result(document.activeElement===email && shown(message) &&
          /e-?posta|email/i.test(message.textContent),
          '이메일 오류 문구와 함께 포커스가 이메일 칸으로 이동합니다.',
          '도메인 확장자가 없는 주소에 대한 이메일 오류 문구가 없습니다.');
      }
      case 'rojas-blank-message': {
        const records=JSON.parse(localStorage.getItem('contact_submissions') || '[]');
        check(Array.isArray(records),'Invalid submissions format');
        if (records.length===0) {
          value('#cf-name','Review');
          value('#cf-email','qa@example.invalid');
          value('#cf-message','   ');
        } else {
          check(records.length===1 && records[0].name==='Review' &&
            records[0].email==='qa@example.invalid' && records[0].message.trim()==='',
            'Unexpected submission');
        }
        return result(records.length===0,'공백 메시지가 저장되지 않습니다.','내용이 공백뿐인 문의가 한 건 저장되었습니다.');
      }
      case 'classic-negative-price': {
        value('#name','Classic');
        const amount=value('#price','-10');
        check(shown(amount) && document.activeElement!==amount,'Price must be visible and blurred');
        return result(amount.validity.rangeUnderflow && amount.matches(':invalid'),
          '음수 가격을 허용 범위 밖으로 처리합니다.','음수 가격을 유효한 값으로 처리합니다.');
      }
      case 'shike-dark-mode': {
        const active=document.body.classList.contains('dark');
        const stored=localStorage.getItem('foodapp.dark')==='1' || localStorage.getItem('darkMode')==='true';
        return result(active&&stored,'어두운 테마가 적용되고 로컬에 저장됩니다.','테마와 저장된 설정이 바뀌지 않습니다.');
      }
      case 'todo-space-only': {
        const list=[...document.querySelectorAll('.tasks-content .task-box')].filter(shown);
        const count=one('.tasks-count span');
        check(list.length>0 && /^Plan/.test(list[0].textContent.trim()) && shown(count),'Plan not added');
        return result(list.length===1 && Number(count.textContent)===1,
          'Plan만 남고 할 일 개수가 1입니다.','빈 할 일까지 등록되어 개수가 2가 됩니다.');
      }
      default: throw Error('Unknown case ' + key);
    }
  },id);
}
