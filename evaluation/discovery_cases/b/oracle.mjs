export async function evaluate(page, id) {
  if (!['uni-fees', 'uni-study', 'warning-key', 'warning-back'].includes(id)) throw Error('Unknown case');
  return page.evaluate(id => {
    const active = document.activeElement;
    const visible = node => node.getClientRects().length > 0 && getComputedStyle(node).visibility !== 'hidden';
    if (id.startsWith('uni-')) {
      const nested = id === 'uni-fees';
      const root = document.querySelector('#menubar1');
      const opener = root.children[nested ? 1 : 2].querySelector('a');
      const parent = opener.nextElementSibling;
      const item = parent.children[1].querySelector('a');
      const open = [...root.querySelectorAll('[role="menu"]')].filter(visible);
      const passed = nested ? active === item && open.length === 1 && open[0] === parent
                            : active === opener && !open.length;
      return {defect:!passed, evidence:'열려 있는 하위 메뉴 '+open.length+'개 · 포커스 '+active.innerText.trim().slice(0,45)};
    }
    const modal = document.querySelector('#modal_5');
    const opener = document.querySelector('[data-modal-open="modal_5"]');
    if (!modal || !opener) throw Error('Missing fixture');
    return {defect:visible(modal)||active!==opener,
            evidence:'경고창 '+(visible(modal)?'열림':'닫힘')+' · 최초 실행 버튼으로 포커스 '+(active===opener?'복귀':'미복귀')};
  },id);
}
