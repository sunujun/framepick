// Predicates inspect the live UI, independently of the revision and URL.
export async function evaluate(page, id) {
  return page.evaluate(id=>{
    if (id==='sandhu-escape'||id==='sandhu-close') {
      const modal=document.querySelector('#modal');
      const card=document.querySelector('a.card[aria-label*="Enterprise Analytics Dashboard"]');
      if (!card || !modal || !/enterprise analytics/i.test(document.querySelector('#modal-title').textContent)) {
        throw Error('Could not confirm the selected case study');
      }
      if (modal.classList.contains('open')) return {defect:true, evidence:'사례 창이 열려 있음'};
      if (id==='sandhu-close') return {defect:false, evidence:'사례 창이 닫힘'};
      const restored=document.activeElement===card;
      return {defect:!restored, evidence:restored?'사례 창 닫힘 · 원래 카드로 포커스 복귀':'사례 창 닫힘 · 원래 카드로 포커스 미복귀'};
    }
    if (id==='kash-escape'||id==='kash-cancel') {
      const form=document.querySelector('#modal-overlay');
      const open=!!(form && form.getClientRects().length && getComputedStyle(form).visibility!=='hidden');
      return {defect:open,evidence:open?'운동 기록 창이 열려 있음':'운동 기록 창이 닫힘'};
    }
    throw Error('Unknown task');
  },id);
}
