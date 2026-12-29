// Observe the user outcome. Network evidence is a cross-check, not the verdict.
import assert from 'node:assert/strict';
export async function evaluate(page,id){
  const o=await page.evaluate(id=>{
    const visible=e=>e && e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden' && Number(getComputedStyle(e).opacity)>0;
    const text=s=>[...document.querySelectorAll(s)].filter(visible).map(e=>e.innerText.trim()).join(' ');
    const req=performance.getEntriesByType('resource').filter(r=>r.initiatorType==='fetch');
    const hit=(name,count=1)=>req.filter(r=>new URL(r.name).pathname.endsWith('/'+name)&&r.responseStatus===200).length>=count;
    const result=(ok,yes,no,network)=>({ok:!!ok,yes,no,network});
    switch(id){
      case 'cup-fixtures':
        return result(text('h3').includes('Group A') && /Mexico/.test(document.body.innerText),'A조 경기와 멕시코 표시','A조 경기 목록을 표시하지 못함',hit('world_cup_data.json'));
      case 'encounter-roster': {
        const list=document.querySelector('#enc-roster-select');
        if(!visible(list))throw Error('Encounter not open');
        return result([...list.options].some(o=>/Ren Suzuki/.test(o.textContent)),'명단에서 Ren Suzuki 선택 가능','명단에 Ren Suzuki 선택지 없음',hit('roster.json'));
      }
      case 'curso-module':
        if(!location.pathname.endsWith('/lesson.html')||!location.search.includes('M01'))throw Error('lesson destination');
        return result(text('#lessonTitle').includes('Inmunopatogénesis aplicada y endotipos clínicos')&&text('#lessonContent').length>40,'첫 강의 제목과 본문 표시','첫 강의의 제목이나 본문 로드 실패',hit('curso.json'));
      case 'topics-tools':{
        const titles=text('.topic-card-title');
        return result(titles.includes('Playwright') && titles.includes('MCP Servers'),'도구 카드 두 종류 모두 표시','도구 카드를 불러오지 못함',hit('topics.json'));
      }
      case 'signal-log':{
        if(document.querySelector('#signal-search').value!=='US-Iran')throw Error('query');
        const matches=[...document.querySelectorAll('tbody tr')].filter(r=>visible(r)&&/US-Iran/i.test(r.innerText));
        return result(matches.length===2,'검색 결과 두 행 표시','일치하는 두 행을 표시하지 못함',hit('accuracy.json'));
      }
      case 'bird-library': {
        const library=text('#quizLibrary').toLowerCase();
        return result(library.includes('africa')&&library.includes('asia'),'아프리카와 아시아 퀴즈 목록 표시','대륙별 퀴즈 목록 로드 실패',hit('quizzes.json'));
      }
      case 'spanish-map':
        return result(visible(document.querySelector('#map-canvas'))&&!visible(document.querySelector('#loading-screen')),'단어 세트 세 개 로드 후 지도 표시','초기 로딩 화면에 머무름',[1,2,3].every(n=>hit('world'+n+'.json')));
      case 'luong-load':
      case 'ar-load':{
        const top=document.elementFromPoint(innerWidth/2,innerHeight/2);
        if(!top||document.body.innerText.length<200)throw Error('unexpected page');
        return result(!top.closest('#loader,.loader-curtain')&&![...document.querySelectorAll('#loader')].some(visible),'로딩 레이어 해제 후 소개 화면 표시','로딩 레이어가 소개 화면을 가림');
      }
    }
  },id);
  if(o.network!==undefined)assert.equal(o.ok,o.network,id+' network/DOM mismatch');
  return {defect:!o.ok,evidence:o.ok?o.yes:o.no};
}
