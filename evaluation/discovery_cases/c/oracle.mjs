export async function evaluate(page, id) {
  return page.evaluate(id => {
    const shown = s => {
      const el = document.querySelector(s);
      return !!el?.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
    };
    const focus = document.activeElement;
    if (id.startsWith('vtc-')) {
      if (!document.querySelector('#pasteModal')) throw Error('Missing manual entry dialog');
      const open = shown('#pasteModal');
      const note = '입력 창 ' + (open ? '열림' : '닫힘') + ' · 포커스 ' +
        (focus.textContent?.trim() && focus.tagName === 'BUTTON' ? focus.textContent.trim() : focus.tagName);
      if (id === 'vtc-return') return { defect: open || focus.id !== 'btnPaste', evidence: note };
      if (id === 'vtc-cycle') return { defect: !open || focus.id !== 'pasteAdd', evidence: note };
      if (id === 'vtc-forward') return { defect: !open || focus.id !== 'pasteCancel', evidence: note };
    }
    if (id === 'maio-keep' || id === 'maio-dismiss') {
      if (!document.querySelector('.dockbtn[data-open="projects"]')) throw Error('Missing workspace');
      const filter = 'input[data-filter="projects"]';
      const input = shown(filter);
      const open = shown('button.wclose[aria-label="Close Projects"]');
      const active = focus.matches(filter);
      return {
        defect: id === 'maio-keep' ? (!open || !input || active) : (open || input),
        evidence: '프로젝트 창 ' + (open ? '열림' : '닫힘') + ' · 필터 ' +
          (input ? '표시' : '숨김') + ' · 필터 포커스 ' + (active ? '있음' : '없음')
      };
    }
    throw Error('Unknown scenario');
  }, id);
}
