// This function runs entirely in the inspected page. Never expose selectors, URLs or input values.
export function menuState() {
  const roots = '[role="menubar"],[role="menu"]';
  const roles = '[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"]';
  const popupSelector = '[aria-haspopup="menu"],[aria-haspopup="true"]';
  const ref = (el, key) => (el?.getAttribute(key) || '').trim().split(/\s+/)
    .filter(Boolean).map(id => document.getElementById(id)).filter(Boolean);
  const name = el => (el?.getAttribute('aria-label') ||
    ref(el, 'aria-labelledby').map(n => n.textContent).join(' ') ||
    el?.innerText || el?.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 72);
  const shown = node => {
    if (!node?.getClientRects().length || node.closest('[inert],[hidden],[aria-hidden="true"]')) return false;
    for (let el = node; el; el = el.parentElement) {
      const style = getComputedStyle(el);
      if (style.visibility !== 'visible' || style.opacity === '0') return false;
    }
    return true;
  };
  if (!document.querySelector(roots + ',' + popupSelector)) {
    return {depth:0, focus:'', popup:false, open:false, owner:'', items:[], chain:[], token:'', visible:[]};
  }
  const candidates = [...document.querySelectorAll(roles + ',' + popupSelector + ',[aria-controls],[aria-owns]')];
  const tokens = new Map(candidates.map((el, index) => [el, String(index + 1)]));
  const bars = [...document.querySelectorAll('[role="menubar"]')];
  const menus = [...document.querySelectorAll('[role="menu"]')];
  const children = new Map(), owners = new Map();
  const register = (trigger, panel) => {
    if (trigger && panel?.matches('[role="menu"]') && trigger !== panel && !owners.has(panel)) {
      owners.set(panel, trigger);
      children.set(trigger, panel);
    }
  };
  for (const el of candidates) {
    for (const panel of [...ref(el, 'aria-controls'), ...ref(el, 'aria-owns')]) register(el, panel);
  }
  for (const panel of menus) {
    // Common patterns: menu labelled by its trigger, or a sibling following the trigger.
    const labelled = ref(panel, 'aria-labelledby').find(e => tokens.has(e));
    const sibling = panel.previousElementSibling;
    register(labelled || (sibling?.matches(roles + ',' + popupSelector) ? sibling : null), panel);
  }
  const active = document.activeElement;
  const current = ref(active, 'aria-activedescendant')[0] || active?.closest(roles + ',' + popupSelector) ||
    (children.has(active) ? active : null);
  const container = current?.closest(roots) || active?.closest(roots);
  const focus = name(current);
  // Ordinals identify repeated labels without leaking IDs. Use the same item ordering
  // regardless of hidden branches. Removing a child never renumbers its own trigger.
  const token = el => tokens.get(el) || '';
  const popup = el => !!el && (children.has(el) || el.matches(popupSelector));
  const open = el => children.has(el) ? shown(children.get(el)) : el?.getAttribute('aria-expanded') === 'true';
  const chain = [], seen = new Set();
  let cursor = container;
  while (cursor?.matches('[role="menu"]') && !seen.has(cursor) && chain.length < 10) {
    seen.add(cursor);
    const trigger = owners.get(cursor);
    chain.unshift({name:name(trigger), token:token(trigger)});
    cursor = trigger?.closest(roots);
  }
  const scope = container || bars.find(shown);
  const items = scope ? [...scope.querySelectorAll(roles)]
    .filter(el => el.closest(roots) === scope && shown(el)).slice(0, 40)
    .map(el => ({name:name(el), popup:popup(el), open:open(el), focused:el === current})) : [];
  const visible = menus.filter(shown).map(panel => token(owners.get(panel))).filter(Boolean);
  return {depth:chain.length, focus, popup:popup(current), open:open(current),
    owner:chain.at(-1)?.name || '', items, chain, token:token(current), visible};
}

export function menuVerdict(frames) {
  const before = frames.at(-2)?.menu;
  const last = frames.at(-1);
  const after = last?.menu;
  const owned = before?.open && before.visible.includes(before.token);
  const trigger = owned ? {name:before.focus, token:before.token} : before?.chain?.at(-1);
  if (!before || !after || !trigger?.token || before.chain.some(item => !item.token) ||
      (last.action?.name !== 'Escape' && last.action?.sig !== 'key:Escape') ||
      !before.visible.includes(trigger.token)) {
    return {defect:null, reason:'닫기 직전의 메뉴와 연결된 상위 항목을 확인하지 못했습니다.'};
  }
  const closed = !after.visible.includes(trigger.token);
  const returned = after.token === trigger.token && after.focus === trigger.name;
  const outer = owned ? before.chain : before.chain.slice(0, -1);
  const retained = after.depth === outer.length && outer.every((parent, i) =>
    after.chain[i]?.token === parent.token && after.visible.includes(parent.token));
  const reason = [
    closed ? '메뉴 닫힘' : '메뉴가 열려 있음',
    returned ? '직전 항목으로 초점 복귀' : '초점 복귀 실패',
    ...(outer.length ? [retained ? '상위 메뉴 유지' : '상위 메뉴를 벗어남'] : [])
  ].join(' · ');
  return {defect:!(closed && returned && retained), reason};
}
