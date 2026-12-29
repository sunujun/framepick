export async function evaluate(page,id) {
  return page.evaluate(id=>{
    const active=document.activeElement;
    if(!active)throw Error('No document focus');
    if(id==='kariri-language'){
      const nav=document.querySelector('#navLinks, #nav');
      const lang=document.querySelector('#langBtn');
      if(!nav||!lang)throw Error('Missing controls');
      const inside=nav.contains(active);
      return {defect:active!==lang,evidence:'헤더에서 정방향 이동 · '+(inside?'닫힌 탐색 메뉴의 링크로 이동':active===lang?'언어 전환 버튼에 도달':'다른 위치로 이동')};
    }
    if(id==='kariri-profile'){
      const intro=document.querySelector('a[href*="linkedin.com/in/"]');
      if(!intro)throw Error('No professional profile');
      const matched=active===intro;
      return {defect:!matched,evidence:'역방향 이동 · 도입부 직업 네트워크 링크에 '+(matched?'도달':'미도달')};
    }
    if(id==='legal-skip'){
      const skip=document.querySelector('.skip-link');
      const logo=document.querySelector('a.logo');
      if(!skip||!logo)throw Error('Missing link');
      const hidden=getComputedStyle(skip).visibility==='hidden';
      return {defect:hidden||active!==logo,evidence:'건너뛰기 링크 '+(hidden?'탐색 불가':'탐색 가능')+' · 이어서 홈 로고에 '+(active===logo?'도달':'미도달')};
    }
    if(id==='legal-consent'){
      const link=document.querySelector('footer a[href="consent.html"]');
      if(!link)throw Error('Missing consent link');
      return {defect:active!==link,evidence:'역방향 이동 · 하단 개인정보 처리 동의 링크에 '+(active===link?'도달':'미도달')};
    }
    throw Error('Unknown case');
  },id);
}
