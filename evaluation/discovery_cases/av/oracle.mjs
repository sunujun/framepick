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
    function stored(name) {
      const data=JSON.parse(localStorage.getItem(name) || '[]');
      check(Array.isArray(data), 'Malformed local cart or list');
      return data;
    }
    switch(key) {
      case 'sirius-consent': {
        const form=one('#analysisForm');
        value('#analysisForm input[name=name]','QA');
        value('#analysisForm input[name=phone]','0000000');
        value('#analysisForm input[name=email]','qa@example.invalid');
        value('#analysisForm input[name=company]','Studio');
        value('#sectorSelect','Gyms');
        const consent=form.querySelector('input[name=kvkk]');
        const invalid=Array.from(form.elements).filter(n=>n.matches(':invalid'));
        check(invalid.every(n=>n===consent),'Unrelated validation error');
        return result(shown(consent) && !consent.checked && consent.validity.valueMissing && form.matches(':invalid'),
          '동의 체크박스가 보이며 선택하지 않으면 폼이 유효하지 않음',
          '다른 필드를 채운 뒤 필수 동의를 확인하지 않고 폼 유효성 검사를 통과함');
      }
      case 'catcafe-recipient': {
        check(shown(value('#vf-recipient-email','')), 'Expected recipient email input');
        const hidden=!shown(one('#vf-recipient')) && !shown(one('#vf-message'));
        return result(hidden,'받는 사람 이메일을 지우면 이름과 메시지 칸이 모두 사라짐',
          '받는 사람 이메일을 지워도 선물 전용 입력란이 남음');
      }
      case 'vitara-waitlist': {
        const email=value('#wl-email','qa.invalid');
        check(email.validity.typeMismatch,'Expected malformed address');
        const error=document.querySelector('#wl-email-error');
        const success=shown(one('#form-success'));
        return result(email===document.activeElement && shown(error) && error.innerText.includes('Please enter a valid email address') && !success,
          '이메일 입력란에 포커스와 오류가 표시되고 성공 안내는 보이지 않음',
          success ? '잘못된 이메일을 입력했는데 대기 명단 등록 성공으로 표시됨' : '오류 표시 또는 이메일 포커스 복귀가 누락됨');
      }
      case 'lightsmith-contact': {
        value('#name','QA');
        const field=value('#email','qa.invalid');
        check(document.activeElement!==field,'Expected focus to leave contact field');
        const hint=field.parentElement.querySelector('.small-hint');
        return result(shown(hint) && hint.innerText.includes('valid email address or phone number'),
          'Tab을 누르면 이메일 주소 또는 전화번호를 확인하라는 안내가 표시됨',
          '잘못된 연락처를 남긴 채 다음 칸으로 이동해도 해당 입력란에 안내가 없음');
      }
      case 'ateneu-lengths': {
        const name=value('#name','A'),message=value('#message','Hi');
        check(shown(name) && shown(message) && message!==document.activeElement,'Incomplete edit');
        const pass=name.validity.tooShort && message.validity.tooShort && name.minLength===2 && message.minLength===3;
        return result(pass,'이름 2자와 메시지 3자 미만인 입력을 모두 길이 오류로 인식함',
          '짧은 이름과 메시지의 최소 길이 조건을 모두 적용하지 못함');
      }
      case 'mowing-phone': {
        value('#name','QA');
        value('#email','qa@example.invalid');
        value('#address','11 Test Lane');
        const phone=value('#phone','');
        return result(shown(phone) && phone===document.activeElement && phone.validity.valueMissing,
          '주소 다음에 필수 전화번호가 바로 표시되며 포커스가 이동함',
          '전화번호 입력란이 접혀 있고 필수값 누락으로 표시되지 않음');
      }
      case 'reading-lock': {
        const rows=stored('reading_challenges');
        check(rows.length===1 && rows[0].year===2035 && rows[0].target===12 && rows[0].locked,
          'Expected one locked 2035 challenge');
        const label=one('.challenge-name'),remove=one('.delete-btn');
        check(shown(label) && label.innerText.includes('2035') && shown(remove),'Expected visible locked row');
        return result(remove.matches(':disabled'),'잠긴 2035년 목표의 삭제 버튼이 비활성화됨',
          '목표 잠금이 저장됐지만 삭제 버튼은 여전히 활성화됨');
      }
      case 'ritual-keep': {
        check(location.pathname==='/product.html' && new URL(location.href).searchParams.get('id')==='1',
          'Expected the product page');
        check(one('#cart-drawer').classList.contains('open'),'Expected open cart drawer');
        const items=stored('111_cart'),names=document.querySelectorAll('#cart-items .cd-iname');
        const valid=items.length===1 && items[0].qty===1 && items[0].name==='KLEOMA' &&
          names.length===1 && shown(names[0]) && names[0].innerText.trim()==='KLEOMA' && one('#cart-count').innerText.trim()==='1';
        return result(valid,'상품 상세 페이지에서도 KLEOMA 한 개가 장바구니에 남아 있음',
          '담은 뒤 상품 상세 페이지로 이동하면 장바구니가 비어 있음');
      }
      case 'worldclass-two': {
        check(location.pathname==='/cart.html','Expected cart destination');
        const rows=document.querySelectorAll('.cart-item');
        check(rows.length>0,'Cart did not render');
        const first=rows[0];
        return result(rows.length===1 && shown(first) && one('.cart-item-sku').innerText.trim()==='001088-1' &&
          one('.cart-item-name').innerText.includes('Brake Booster') && one('.qty-val').value==='2',
          '같은 부품 두 개가 한 줄에 수량 2로 표시됨',
          '같은 부품을 두 번 담았으나 장바구니에는 다른 품목들이 표시됨');
      }
      case 'anchor-cart': {
        one('#gi-relief .add-btn');
        const drawer=document.querySelector('.cart-drawer.is-open');
        const cart=stored('anchor-cart');
        const ok=shown(drawer) && cart.length===1 && cart[0].qty===1 && cart[0].name==='GI Relief' &&
          one('.cart-line-name').innerText.trim()==='GI Relief' && one('.cart-qty span').innerText.trim()==='1';
        return result(ok,'장바구니가 열리고 GI Relief 한 개가 표시됨',
          '추가를 눌러도 장바구니가 열리지 않고 상품도 저장되지 않음');
      }
      case 'hatake-wishlist': {
        const list=one('#wishlist-grid'),saved=stored('wishlist');
        const opened=one('#lightbox').style.display==='flex' && one('#lightbox-description').innerText.includes('Duffel Bag');
        const ok=!opened && saved.length===1 && saved[0].name==='Duffel Bag' && shown(list) &&
          list.querySelectorAll('.product-card').length===1 && list.innerText.includes('Duffel Bag');
        return result(ok,'사진 확대가 열리지 않고 관심 목록에 가방 한 개가 표시됨',
          opened ? '관심 목록에 추가하는 대신 가방 사진 확대가 열림' : '관심 목록에 가방이 저장되지 않음');
      }
      default: throw Error('Unknown functional case ' + key);
    }
  },id);
}
