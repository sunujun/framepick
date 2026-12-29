export async function evaluate(page, id) {
  if (!['fd-escape','fd-return','fd-dismiss'].includes(id)) throw Error('Unknown case');
  return page.evaluate(id => {
    const prefs = id === 'fd-return';
    const key = prefs ? 'settings' : 'stats';
    const panel = document.getElementById(key + 'Backdrop');
    const launcher = document.getElementById(key + 'IconBtn');
    if (!panel || !launcher) throw Error('Missing panel or launcher');
    const visible = !!panel.getClientRects().length && getComputedStyle(panel).visibility !== 'hidden';
    const returned = document.activeElement === launcher;
    const state = (prefs ? '설정 창 ' : '통계 창 ') + (visible ? '표시' : '닫힘');
    return { defect: visible || (prefs && !returned),
             evidence: state + (prefs ? ' · 열기 버튼 포커스 ' + (returned ? '복귀' : '이탈') : '') };
  }, id);
}
