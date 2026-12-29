// Reference-only browser observations. No writes, injected data or simulated application events.
export async function evaluate(page, id) {
  return page.evaluate(key => {
    function one(sel) {
      const nodes = document.querySelectorAll(sel);
      if (nodes.length !== 1) throw Error('Missing or ambiguous node ' + sel);
      return nodes[0];
    }
    const shown = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
      Array.from(el.getClientRects()).some(b=>b.width>0 && b.height>0);
    const result = (ok, text) => ({defect:!ok, evidence:text});
    function cart(name) {
      const entries = JSON.parse(localStorage.getItem(name) || '[]');
      if (!Array.isArray(entries)) throw Error('Bad cart schema');
      return entries;
    }
    switch (key) {
      case 'shopify-progress': {
        const tasks = Array.from(document.querySelectorAll('input[type="checkbox"]'));
        const saved = JSON.parse(localStorage.getItem('seoChecklistStates'));
        if (tasks.length!==35 || !one('#home1').checked || !one('#home2').checked ||
            tasks.filter(x=>x.checked).length!==2 || !saved.home1 || !saved.home2)
          throw Error('Expected two saved homepage tasks');
        const counter = document.querySelector('.progress-counter');
        const text = counter && shown(counter) ? counter.innerText.trim().split('\n')[0] : '';
        return result(/2 of 35 done \(6%\)/.test(text),
          '두 항목 완료 상태 저장 후 ' + (text ? '진척도 ' + text : '전체 진척도가 표시되지 않음'));
      }
      case 'noir-quantity': {
        const stored = cart('cart');
        if (stored.length!==1 || stored[0].name!=='Noir Essence' || stored[0].quantity!==2)
          throw Error('Expected two units of the same perfume in storage');
        const badge = one('.cart-count');
        return result(shown(badge) && badge.textContent.trim()==='2',
          '향수 두 개 저장 후 장바구니 수량은 ' + badge.textContent.trim() + '개로 표시됨');
      }
      case 'zarek-sunglasses': {
        const stored = cart('zarek-cart');
        if (location.pathname==='/') {
          one('.featured__cta');
          return result(false, '추천 상품 담기 후 홈에 머물렀으며 저장된 상품은 ' + stored.length + '개');
        }
        if (location.pathname!=='/cart.html') throw Error('Unexpected navigation');
        const name = one('.cart-item__name');
        const quantity = one('[data-cart-qty]');
        const badge = one('[data-cart-count]');
        const ok = stored.length===1 && stored[0].id==='geometric-sunglasses' && stored[0].qty===1 &&
          shown(name) && name.innerText.includes('Geometric Metal Frame Sunglasses') &&
          quantity.value==='1' && shown(badge) && badge.innerText.trim()==='1';
        return result(ok, ok ? '장바구니로 이동하고 선글라스 한 개와 수량 1이 표시됨' : '담긴 상품과 표시된 상품·수량이 일치하지 않음');
      }
      case 'streetstore-heart': {
        if (location.pathname==='/product-patte-elephant.html') {
          one('h1.product-name');
          return result(false, '하트를 누르자 관심 표시 대신 청바지 상세 화면으로 이동함');
        }
        if (location.pathname!=='/') throw Error('Unexpected navigation');
        const heart = one('.product-card:first-child .wishlist-btn');
        const ok = shown(heart) && heart.innerText.trim()==='♥';
        return result(ok, ok ? '홈 화면에 머물며 해당 상품의 하트가 채워짐' : '홈 화면에서 하트가 채워지지 않음');
      }
      case 'solar-quantity': {
        const stored = cart('solarCart');
        const item = one('#cartItems h4');
        if (stored.length!==1 || stored[0].id!==1 || !item.innerText.includes('LONGi Hi-MO X10 645W') ||
            !one('#cartSidebar').classList.contains('active')) throw Error('Expected the cart with the selected panel');
        const count = one('#cartCount').innerText.trim();
        const qty = one('.cart-item-qty span').innerText.trim();
        return result(stored[0].qty===99 && count==='99' && qty==='99',
          '100개 입력 후 저장된 수량 ' + stored[0].qty + '개, 장바구니 상품 ' + qty + '개, 배지 ' + count + '개');
      }
      default: throw Error('Unknown local data case ' + key);
    }
  },id);
}
